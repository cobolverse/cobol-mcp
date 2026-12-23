# SPDX-License-Identifier: MIT
"""The Model Context Protocol over stdin and stdout, for both eras of it.

Since revision 2026-07-28 MCP is stateless: every request says which version
it speaks, in _meta. Before that a session started with `initialize`. Clients
of both kinds are in use, so this server answers both, request by request.
https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning
"""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback

from . import __version__, runner, tools
from .workspace import Opener, ToolError

MODERN = ("2026-07-28",)
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
META = "io.modelcontextprotocol/"
INFO = {"name": "cobol-mcp", "title": "COBOL tools", "version": __version__,
        "websiteUrl": "https://cobolverse.github.io/cobol-mcp/"}
CAPABILITIES = {"tools": {}}
DAY_MS = 86_400_000

PARSE_ERROR, INVALID_REQUEST = -32700, -32600
NO_METHOD, INVALID_PARAMS, INTERNAL = -32601, -32602, -32603
UNSUPPORTED_VERSION = -32022


class RpcError(Exception):
    def __init__(self, code: int, message: str, data=None):
        super().__init__(message)
        self.code, self.data = code, data


class Server:
    def __init__(self, opener: Opener, out):
        self.opener = opener
        self.out = out
        self.write_lock = threading.Lock()
        self.calls: dict = {}          # request id -> its Context
        self.calls_lock = threading.Lock()
        self.threads: set[threading.Thread] = set()

    # -- messages ----------------------------------------------------------

    def send(self, message: dict) -> None:
        line = json.dumps({"jsonrpc": "2.0", **message}, ensure_ascii=False)
        with self.write_lock:
            # COBOL source can hold bytes that aren't UTF-8; JSON can't.
            self.out.write(line.encode("utf-8", "replace") + b"\n")
            self.out.flush()

    def serve(self, lines) -> None:
        for line in lines:
            if line.strip():
                self.receive(line)
        # The client is gone, and nobody will read what is still running.
        with self.calls_lock:
            for ctx in self.calls.values():
                ctx.cancel()
        for t in list(self.threads):
            t.join(timeout=10)

    def receive(self, line: bytes) -> None:
        try:
            message = json.loads(line)
        except ValueError:
            self.send({"id": None, "error": {
                "code": PARSE_ERROR, "message": "not JSON"}})
            return
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            self.send({"id": None, "error": {
                "code": INVALID_REQUEST,
                "message": "not a JSON-RPC 2.0 message"}})
            return
        if "method" not in message:
            return  # a response, and this server never asks anything
        ident = message.get("id")
        if ident is None:
            self.notified(message)
            return
        if not isinstance(ident, (str, int)) or \
                not isinstance(message["method"], str):
            self.send({"id": None, "error": {
                "code": INVALID_REQUEST, "message": "bad id or method"}})
            return
        try:
            result = self.answer(message)
        except RpcError as e:
            self.fail(ident, e)
        except Exception:
            traceback.print_exc()
            self.fail(ident, RpcError(INTERNAL, "internal error"))
        else:
            if result is not None:
                self.send({"id": ident, "result": result})

    def fail(self, ident, e: RpcError) -> None:
        error = {"code": e.code, "message": str(e)}
        if e.data is not None:
            error["data"] = e.data
        self.send({"id": ident, "error": error})

    def notified(self, message: dict) -> None:
        if message["method"] == "notifications/cancelled":
            params = message.get("params")
            ident = params.get("requestId") if isinstance(params, dict) \
                else None
            with self.calls_lock:
                ctx = self.calls.get(ident) \
                    if isinstance(ident, (str, int)) else None
            if ctx:
                ctx.cancel()

    # -- requests ----------------------------------------------------------

    def answer(self, message: dict) -> dict | None:
        method, params = message["method"], message.get("params") or {}
        if not isinstance(params, dict):
            raise RpcError(INVALID_PARAMS, "params must be an object")
        meta = params.get("_meta") or {}
        modern = META + "protocolVersion" in meta or \
            method == "server/discover"
        if modern:
            self.check_meta(meta)

        if method == "tools/call":
            self.start_call(message["id"], params, meta, modern)
            return None
        if method == "tools/list":
            result = {"tools": [t.listing() for t in tools.TOOLS]}
            return self.finish(result, modern, cache=True)
        if modern and method == "server/discover":
            return self.finish({
                "supportedVersions": list(MODERN),
                "capabilities": CAPABILITIES,
                "instructions": tools.INSTRUCTIONS}, True, cache=True)
        if not modern and method == "initialize":
            asked = params.get("protocolVersion")
            return {"protocolVersion": asked if asked in LEGACY
                    else LEGACY[0],
                    "capabilities": CAPABILITIES, "serverInfo": INFO,
                    "instructions": tools.INSTRUCTIONS}
        if not modern and method == "ping":
            return {}
        raise RpcError(NO_METHOD, f"no method {method}")

    @staticmethod
    def check_meta(meta: dict) -> None:
        version = meta.get(META + "protocolVersion")
        if not isinstance(version, str) or not isinstance(
                meta.get(META + "clientCapabilities"), dict):
            raise RpcError(INVALID_PARAMS, f"_meta needs {META}"
                           f"protocolVersion and {META}clientCapabilities")
        if version not in MODERN:
            raise RpcError(UNSUPPORTED_VERSION,
                           "Unsupported protocol version",
                           {"supported": list(MODERN), "requested": version})

    @staticmethod
    def finish(result: dict, modern: bool, cache: bool = False) -> dict:
        """The fields every result has since 2026-07-28."""
        if modern:
            result = {"resultType": "complete", **result,
                      "_meta": {META + "serverInfo": INFO}}
            if cache:
                result.update(ttlMs=DAY_MS, cacheScope="public")
        return result

    # -- tool calls --------------------------------------------------------

    def start_call(self, ident, params: dict, meta: dict,
                   modern: bool) -> None:
        """Each call gets a thread, so a long one doesn't hold up the rest."""
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in tools.BY_NAME:
            raise RpcError(INVALID_PARAMS, f"no tool {name!r}")
        if not isinstance(args, dict):
            raise RpcError(INVALID_PARAMS, "arguments must be an object")
        ctx = runner.Context(self.reporter(meta.get("progressToken")))
        with self.calls_lock:
            if ident in self.calls:
                raise RpcError(INVALID_REQUEST, "that id is in use")
            self.calls[ident] = ctx

        def work() -> None:
            try:
                result = self.finish(self.call(name, args, ctx), modern)
                if not ctx.cancelled.is_set():
                    self.send({"id": ident, "result": result})
            except runner.Cancelled:
                pass  # a cancelled request gets no response
            except Exception:
                traceback.print_exc()
                self.fail(ident, RpcError(INTERNAL, "internal error"))
            finally:
                with self.calls_lock:
                    self.calls.pop(ident, None)
                self.threads.discard(thread)

        thread = threading.Thread(target=work, daemon=True)
        self.threads.add(thread)
        thread.start()

    def reporter(self, token):
        if token is None:
            return None
        count = iter(range(1, 1 << 30))

        def report(message: str) -> None:
            self.send({"method": "notifications/progress", "params": {
                "progressToken": token, "progress": next(count),
                "message": message}})
        return report

    def call(self, name: str, args: dict, ctx: runner.Context) -> dict:
        try:
            data = tools.call(name, args, self.opener, ctx)
        except ToolError as e:
            return {"content": [{"type": "text", "text": str(e)}],
                    "isError": True}
        text = json.dumps(data, ensure_ascii=False, indent=1)
        return {"content": [{"type": "text", "text": text}],
                "structuredContent": data, "isError": False}


def serve(opener: Opener) -> None:
    # Only protocol messages may reach the client. Keep the real stdout, and
    # point file descriptor 1 at stderr for anything that prints by mistake.
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    Server(opener, out).serve(sys.stdin.buffer)
