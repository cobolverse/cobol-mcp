# SPDX-License-Identifier: MIT
"""The pieces, without COBOL installed."""

import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from cobol_mcp import compilers, explain, reduce, runner, tools, workspace
from cobol_mcp.workspace import Opener, ToolError

FIXED = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n"


class Running(unittest.TestCase):
    def test_result(self):
        """TC-RUN-001"""
        r = runner.run(["sh", "-c", "cat; echo no >&2; exit 3"], stdin="hi",
                       timeout=5)
        self.assertEqual((r.stdout, r.stderr, r.returncode),
                         ("hi", "no\n", 3))

    def test_time_limit_takes_the_children_too(self):
        """TC-RUN-002"""
        start = time.monotonic()
        r = runner.run(["sh", "-c", "sleep 30 & sleep 30"], timeout=0.5)
        self.assertTrue(r.timed_out)
        self.assertIsNone(r.returncode)
        self.assertLess(time.monotonic() - start, 5)

    def test_flood_is_stopped(self):
        """TC-RUN-003"""
        r = runner.run(["yes"], timeout=20, limit=10_000)
        self.assertTrue(r.truncated)
        self.assertFalse(r.timed_out)
        self.assertEqual(len(r.stdout), 10_000)

    def test_signal_is_named(self):
        """TC-RUN-004"""
        r = runner.run(["sh", "-c", "kill -SEGV $$"], timeout=5)
        self.assertEqual(r.signal, "SIGSEGV")

    def test_programs_dont_see_our_environment(self):
        """TC-RUN-005"""
        os.environ["COBOL_MCP_TEST_TOKEN"] = "hunter2"
        self.addCleanup(os.environ.pop, "COBOL_MCP_TEST_TOKEN")
        r = runner.run(["env"], env=runner.program_env("/tmp"), timeout=5)
        self.assertNotIn("hunter2", r.stdout)
        self.assertIn("HOME=/tmp", r.stdout)


class Workspaces(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve()
        self.root = self.base / "project"
        (self.root / "copy").mkdir(parents=True)
        (self.root / "a.cbl").write_text(FIXED)
        (self.base / "secret.cbl").write_text(FIXED)
        self.opener = Opener([self.root])

    def open(self, **args):
        ws = self.opener.open(args)
        self.addCleanup(workspace.close, ws)
        return ws

    def test_paths_stay_inside_the_roots(self):
        """TC-WS-001"""
        (self.root / "link.cbl").symlink_to(self.base / "secret.cbl")
        for path in ("../secret.cbl", str(self.base / "secret.cbl"),
                     "link.cbl", "missing.cbl", "copy"):
            with self.subTest(path), self.assertRaises(ToolError):
                self.opener.open({"path": path})

    def test_works_on_a_copy_and_cleans_up(self):
        """TC-WS-002"""
        ws = self.opener.open({"path": "a.cbl"})
        self.assertFalse(ws.main.is_relative_to(self.root))
        self.assertEqual(ws.includes, [self.root, self.root / "copy"])
        self.assertEqual(ws.relabel(f"{ws.main}:3: x"), "a.cbl:3: x")
        workspace.close(ws)
        self.assertFalse(ws.dir.exists())

    def test_copybook_names_are_plain(self):
        """TC-WS-003"""
        ws = self.open(source=FIXED, copybooks={"REC": "01 X PIC X."})
        self.assertTrue((ws.dir / "copy" / "REC.cpy").is_file())
        for name in ("../x.cpy", "/etc/x", "a\\b", ".."):
            with self.subTest(name), self.assertRaises(ToolError):
                self.opener.open({"source": FIXED, "copybooks": {name: ""}})

    def test_source_or_path(self):
        """TC-WS-004"""
        for args in ({}, {"source": FIXED, "path": "a.cbl"},
                     {"source": "  \n"}):
            with self.subTest(args), self.assertRaises(ToolError):
                self.opener.open(args)

    def test_format(self):
        """TC-WS-005"""
        free = "IDENTIFICATION DIVISION.\nPROGRAM-ID. A.\n"
        self.assertFalse(self.open(source=FIXED).free)
        self.assertTrue(self.open(source=free).free)
        self.assertTrue(self.open(source=FIXED, format="free").free)


class Diagnostics(unittest.TestCase):
    def test_every_compilers_messages(self):
        """TC-DIAG-001"""
        ws = Opener([Path.cwd()]).open({"source": FIXED})
        self.addCleanup(workspace.close, ws)
        text = (f"{ws.main}:2: error: 'X' is not defined\n"
                f"{ws.main}:2: warning: unused [-Wunused]\n"
                f"{ws.main}:2:9: error: syntax error\n"
                "error: line 2: unsupported statement\n"
                "<command-line>: warning: _FORTIFY_SOURCE redefined\n"
                "something else\n")
        found, rest = compilers.parse(text, ws)
        self.assertEqual([(d["severity"], d["line"]) for d in found],
                         [("error", 2), ("warning", 2), ("error", 2),
                          ("error", 2)])
        self.assertEqual(found[0]["source"], "PROGRAM-ID. A.")
        self.assertEqual(found[1]["code"], "unused")
        self.assertEqual(found[2]["column"], 9)
        self.assertEqual(rest, ["something else"])


class Arguments(unittest.TestCase):
    def test_checked_against_the_schema(self):
        """TC-ARG-001"""
        t = tools.BY_NAME["reduce_cobol"]
        rule = tools.schema(t.properties, t.required)
        good = {"source": "x", "problem": "crash", "budget_seconds": 5}
        self.assertIsNone(tools.invalid(good, rule))
        for change, word in (
                ({"problem": "ugly"}, "one of"), ({"nope": 1}, "nope"),
                ({"budget_seconds": 1}, "from 5"),
                ({"budget_seconds": True}, "number"),
                ({"compilers": ["gcc"]}, "compilers[0]"),
                ({"copybooks": {"A": 1}}, "copybooks.A")):
            with self.subTest(change):
                self.assertIn(word, tools.invalid({**good, **change}, rule))
        self.assertIn("required", tools.invalid({"source": "x"}, rule))

    def test_long_output_keeps_both_ends(self):
        """TC-ARG-002"""
        s = tools.clip("a" * 50_000 + "z")
        self.assertLess(len(s), 21_000)
        self.assertTrue(s.startswith("a") and s.endswith("z"))
        self.assertEqual(tools.clip("short"), "short")


class UnitTesting(unittest.TestCase):
    def test_a_slow_compiler_gets_time(self):
        """TC-UNIT-003"""
        calls = []

        def tool(name, args, **more):
            calls.append(float(args[args.index("--timeout") + 1])
                         if "--timeout" in args else None)
            if "--junit" in args:
                Path(args[args.index("--junit") + 1]).write_text(
                    "<testsuites/>")
            return runner.Result(1, "timed out after 81s", "", 1.0)

        with mock.patch.multiple(tools.toolbox, run=tool,
                                 ensure=lambda name: Path(name)), \
                mock.patch.object(compilers, "need", lambda name: name):
            r = tools.call("test_cobol", {
                "source": FIXED, "suite": "x", "coverage": True,
                "timeout_seconds": 1}, Opener([Path.cwd()]),
                runner.Context())
        self.assertGreaterEqual(calls[0], 20)
        self.assertGreaterEqual(calls[1], 60)
        self.assertIn("too long", r["coverage"]["unavailable"])


class Reducing(unittest.TestCase):
    def test_pin_survives_renaming(self):
        """TC-RED-001"""
        p = reduce.pin("subscript of 'WS-E' out of bounds: 7 (x)")
        self.assertTrue(re.search(p, "subscript of 'D1' out of bounds: 12"
                                  " (x)"))
        self.assertFalse(re.search(p, "'D1' is not defined"))

    def test_shape_ignores_values(self):
        """TC-RED-002"""
        self.assertEqual(reduce.shape("A 1\nPAY 12.50", "A 1\nPAY 12.5"),
                         reduce.shape("X\nSUM 9.75", "X\nSUM 9.7"))
        self.assertNotEqual(reduce.shape("1", "-1"), reduce.shape("1", "2"))
        self.assertEqual(reduce.shape("1", ""), ["9", "<nothing>"])

    def test_no_new_errors(self):
        """TC-RED-003"""
        first = ["'X' is not defined", "syntax error, unexpected 7"]
        shows, facts = reduce._turned_down(None, None, first)
        self.assertTrue(shows)
        match, also = re.compile(facts["match"]), facts["also"]
        for messages, want in (
                (["'Y' is not defined"], True),
                (["syntax error, unexpected 9", "'Y' is not defined"], True),
                (["syntax error, unexpected 9"], False),
                (["PROGRAM-ID header missing", "'Y' is not defined"],
                 False)):
            with self.subTest(messages):
                self.assertEqual(
                    reduce._turned_down(match, also, messages)[0], want)


def para(name, *stmts):
    return {"name": name, "pos": {"line": 1, "col": 8, "file": 0},
            "sentences": [{"statements": [
                {"pos": {"line": 1, "col": 12, "file": 0}, "stmt": s}
                for s in stmts]}]}


def program(*paras):
    return explain.Program({
        "name": "P", "pos": {"line": 1}, "nested": [],
        "data": {"files": [], "working_storage": [], "local_storage": [],
                 "linkage": []},
        "procedure": {"declaratives": [], "sections": [
            {"name": "", "paragraphs": list(paras)}]}}, 10)


def perform(first, last=None):
    return {"type": "Perform", "kind": {"type": "Once"}, "body": None,
            "target": {"from": first, "thru": last}}


def goto(name):
    return {"type": "GoTo", "targets": [name], "depending": None}


STOP = {"type": "Stop", "kind": {"type": "Run", "returning": None}}
NOP = {"type": "Continue"}


class Flow(unittest.TestCase):
    def names(self, p, which):
        return [p.paragraphs[i].name for i in sorted(which)]

    def test_performed_paragraphs_return(self):
        """TC-FLOW-001"""
        p = program(para("MAIN", perform("A"), STOP), para("A", NOP),
                    para("B", NOP))
        self.assertEqual(self.names(p, p.reached), ["MAIN", "A"])
        self.assertEqual(p.falls, [])

    def test_missing_stop_run(self):
        """TC-FLOW-002"""
        p = program(para("MAIN", perform("A")), para("A", NOP))
        self.assertEqual(self.names(p, p.falls), ["MAIN"])

    def test_go_to_the_exit_of_a_range(self):
        """TC-FLOW-003"""
        p = program(para("MAIN", perform("A", "A-EXIT"), STOP),
                    para("A", goto("A-EXIT")), para("A-EXIT", NOP),
                    para("B", NOP))
        self.assertEqual(p.falls, [])
        self.assertEqual(self.names(p, p.reached), ["MAIN", "A", "A-EXIT"])

    def test_go_to_out_of_a_perform_never_returns(self):
        """TC-FLOW-004"""
        p = program(para("MAIN", perform("A"), STOP), para("A", goto("C")),
                    para("B", NOP), para("C", NOP), para("D", NOP))
        self.assertEqual(self.names(p, p.falls), ["C"])
        self.assertNotIn("B", self.names(p, p.reached))


if __name__ == "__main__":
    sys.exit(unittest.main())
