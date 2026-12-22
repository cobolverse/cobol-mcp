# SPDX-License-Identifier: MIT
"""The protocol, both eras, without COBOL installed."""

import io
import json
import time
import unittest
from pathlib import Path
from unittest import mock

from cobol_mcp import runner, server, tools
from cobol_mcp.workspace import Opener, ToolError

V = "io.modelcontextprotocol/protocolVersion"
C = "io.modelcontextprotocol/clientCapabilities"
MODERN = {V: "2026-07-28", C: {}}


def talk(*messages, wait=0.0):
    """What the server answers, by id; notifications under None."""
    out = io.BytesIO()
    s = server.Server(Opener([Path.cwd()]), out)

    def lines():
        for m in messages:
            yield m if isinstance(m, bytes) else json.dumps(m).encode()
        for t in list(s.threads):
            t.join(timeout=wait or 5)
    s.serve(lines())
    answers = {}
    for line in out.getvalue().splitlines():
        m = json.loads(line)
        answers.setdefault(m.get("id"), []).append(m)
    return answers


def ask(method, ident=1, meta=None, **params):
    if meta is not None:
        params["_meta"] = meta
    return {"jsonrpc": "2.0", "id": ident, "method": method,
            "params": params}


class Legacy(unittest.TestCase):
    def test_handshake(self):
        """TC-MCP-001"""
        a = talk(ask("initialize", protocolVersion="2025-06-18",
                     capabilities={}),
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 ask("ping", 2), ask("tools/list", 3))
        self.assertEqual(a[1][0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(a[1][0]["result"]["serverInfo"]["name"],
                         "cobol-mcp")
        self.assertEqual(a[2][0]["result"], {})
        self.assertNotIn("resultType", a[3][0]["result"])
        self.assertNotIn(None, a)

    def test_unknown_version_gets_the_newest_we_have(self):
        """TC-MCP-002"""
        a = talk(ask("initialize", protocolVersion="1999-01-01"))
        self.assertEqual(a[1][0]["result"]["protocolVersion"], "2025-11-25")


class Modern(unittest.TestCase):
    def test_discover(self):
        """TC-MCP-003"""
        r = talk(ask("server/discover", meta=MODERN))[1][0]["result"]
        self.assertEqual(r["supportedVersions"], ["2026-07-28"])
        self.assertEqual(r["resultType"], "complete")
        self.assertEqual(r["cacheScope"], "public")
        self.assertGreater(r["ttlMs"], 0)
        self.assertIn("io.modelcontextprotocol/serverInfo", r["_meta"])

    def test_unsupported_version(self):
        """TC-MCP-004"""
        e = talk(ask("tools/list", meta={**MODERN, V: "1900-01-01"}))
        e = e[1][0]["error"]
        self.assertEqual(e["code"], -32022)
        self.assertEqual(e["data"], {"supported": ["2026-07-28"],
                                     "requested": "1900-01-01"})

    def test_required_meta(self):
        """TC-MCP-005"""
        for meta in ({V: "2026-07-28"}, {}):
            e = talk(ask("server/discover", meta=meta))[1][0]["error"]
            self.assertEqual(e["code"], -32602)

    def test_no_ping_or_initialize(self):
        """TC-MCP-006"""
        a = talk(ask("ping", 1, MODERN), ask("initialize", 2, MODERN))
        self.assertEqual(a[1][0]["error"]["code"], -32601)
        self.assertEqual(a[2][0]["error"]["code"], -32601)

    def test_list_is_stable_and_valid(self):
        """TC-MCP-007"""
        a = talk(ask("tools/list", 1, MODERN), ask("tools/list", 2, MODERN))
        self.assertEqual(a[1][0]["result"], a[2][0]["result"])
        for t in a[1][0]["result"]["tools"]:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertIn("readOnlyHint", t["annotations"])


class Broken(unittest.TestCase):
    def test_errors(self):
        """TC-MCP-008"""
        a = talk(b"{nope", b"[]", ask("nope/nope"),
                 ask("tools/call", 2, name="nope"),
                 ask("tools/call", 3, name="run_cobol", arguments=[1]),
                 {"jsonrpc": "2.0", "id": [1], "method": "ping"})
        self.assertEqual([m["error"]["code"] for m in a[None]],
                         [-32700, -32600, -32600])
        self.assertEqual(a[1][0]["error"]["code"], -32601)
        self.assertEqual(a[2][0]["error"]["code"], -32602)
        self.assertEqual(a[3][0]["error"]["code"], -32602)


class Calls(unittest.TestCase):
    def patched(self, fn):
        return mock.patch.object(tools, "call", fn)

    def test_result(self):
        """TC-MCP-009"""
        with self.patched(lambda *a: {"text": "caf\u00e9 \udc80"}):
            r = talk(ask("tools/call", meta=MODERN, name="lint_cobol"))
        r = r[1][0]["result"]
        self.assertEqual(r["structuredContent"], {"text": "caf\u00e9 ?"})
        self.assertEqual(json.loads(r["content"][0]["text"]),
                         r["structuredContent"])
        self.assertEqual(r["resultType"], "complete")

    def test_tool_error_is_a_result(self):
        """TC-MCP-010"""
        def fail(*a):
            raise ToolError("no such file: x.cbl")
        with self.patched(fail):
            r = talk(ask("tools/call", name="lint_cobol"))[1][0]["result"]
        self.assertTrue(r["isError"])
        self.assertIn("x.cbl", r["content"][0]["text"])

    def test_crash_is_an_internal_error(self):
        """TC-MCP-011"""
        def crash(*a):
            raise ZeroDivisionError("secret detail")
        with self.patched(crash), mock.patch("traceback.print_exc"):
            e = talk(ask("tools/call", name="lint_cobol"))[1][0]["error"]
        self.assertEqual(e, {"code": -32603, "message": "internal error"})

    def test_progress(self):
        """TC-MCP-012"""
        def work(name, args, opener, ctx):
            ctx.progress("one")
            ctx.progress("two")
            return {}
        with self.patched(work):
            a = talk(ask("tools/call", meta={"progressToken": "p"},
                         name="lint_cobol"))
            quiet = talk(ask("tools/call", name="lint_cobol"))
        self.assertEqual([(m["params"]["progressToken"],
                           m["params"]["progress"],
                           m["params"]["message"]) for m in a[None]],
                         [("p", 1, "one"), ("p", 2, "two")])
        self.assertNotIn(None, quiet)

    def test_cancel_kills_the_program_and_answers_nothing(self):
        """TC-MCP-013"""
        def work(name, args, opener, ctx):
            runner.run(["sleep", "30"], timeout=60, ctx=ctx)
            return {}
        start = time.monotonic()
        with self.patched(work):
            a = talk(ask("tools/call", name="lint_cobol"), ask("ping", 2),
                     {"jsonrpc": "2.0", "method": "notifications/cancelled",
                      "params": {"requestId": 1}})
        self.assertLess(time.monotonic() - start, 10)
        self.assertNotIn(1, a)
        self.assertIn(2, a)  # answered while the call was running

    def test_client_leaving_stops_the_work(self):
        """TC-MCP-014"""
        def work(name, args, opener, ctx):
            runner.run(["sleep", "30"], timeout=60, ctx=ctx)
            return {}
        start = time.monotonic()
        with self.patched(work):
            talk(ask("tools/call", name="lint_cobol"), wait=0.1)
        self.assertLess(time.monotonic() - start, 10)


if __name__ == "__main__":
    unittest.main()
