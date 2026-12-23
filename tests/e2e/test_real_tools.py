# SPDX-License-Identifier: MIT
"""The real server, compilers and tools, on examples/.

COBOL_MCP_EXPECT lists the compilers that must be there. The tests use every
one that is.
"""

import os
import time
import unittest

from .client import EXAMPLES, Client, ToolFailed

EXPECT = os.environ.get("COBOL_MCP_EXPECT", "gnucobol cobol2rust").split()
PAYROLL = (EXAMPLES / "payroll.cbl").read_text()
STOCK = (EXAMPLES / "stock.cbl").read_text()
COPYBOOKS = {"PAYREC": (EXAMPLES / "copy" / "PAYREC.cpy").read_text()}
PAID = "GROSS   973.75\n"
HELLO = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLO.
       PROCEDURE DIVISION.
           %s
           STOP RUN.
"""


class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = Client()
        cls.addClassCleanup(cls.client.close)
        cls.toolchain = cls.client.call("cobol_toolchain")
        cls.compilers = [n for n, c in cls.toolchain["compilers"].items()
                         if c["installed"]]
        # the ones that can compile examples/payroll.cbl
        cls.complete = [c for c in cls.compilers if c != "ferrobol"]

    def call(self, name, /, **arguments):
        return self.client.call(name, **arguments)

    def refuse(self, words, name, /, **arguments):
        with self.assertRaises(ToolFailed) as e:
            self.call(name, **arguments)
        self.assertIn(words, str(e.exception))


class Compiling(Real):
    def test_toolchain(self):
        """TC-TOOL-001"""
        self.assertLessEqual(set(EXPECT), set(self.compilers))
        self.assertTrue(all(t["ready"]
                            for t in self.toolchain["tools"].values()))

    def test_a_good_program(self):
        """TC-COMP-001"""
        for c in self.complete:
            with self.subTest(c):
                r = self.call("compile_cobol", path="payroll.cbl", compiler=c)
                self.assertEqual(r, {"compiles": True, "compiler": c})

    def test_an_undefined_name(self):
        """TC-COMP-002"""
        broken = PAYROLL.replace("PAY-GROSS TO WS-OUT", "PAY-GROSS TO WS-OOT")
        broken = broken.replace("Z(4)9.99", "9(5)V99")
        for c in self.compilers:
            with self.subTest(c):
                r = self.call("compile_cobol", source=broken, compiler=c,
                              copybooks=COPYBOOKS)
                self.assertFalse(r["compiles"])
                first = r["diagnostics"][0]
                self.assertEqual((first["severity"], first["line"],
                                  first["source"]),
                                 ("error", 15, "MOVE PAY-GROSS TO WS-OOT."))

    def test_an_error_in_a_copybook_names_it(self):
        """TC-COMP-003"""
        bad = COPYBOOKS["PAYREC"].replace("PIC 9(3)V99", "PIC 9(3)Q99")
        r = self.call("compile_cobol", source=PAYROLL,
                      copybooks={"PAYREC": bad})
        self.assertFalse(r["compiles"])
        self.assertIn(("PAYREC.cpy", 4),
                      [(d.get("file", "").split("/")[-1], d["line"])
                       for d in r["diagnostics"]])

    def test_free_format_and_modules(self):
        """TC-COMP-004"""
        main = ('identification division.\nprogram-id. caller.\n'
                'procedure division.\n    call "sub".\n    stop run.\n')
        sub = ('identification division.\nprogram-id. sub.\n'
               'procedure division.\n    display "from sub".\n    goback.\n')
        for c in {"gnucobol", "gcobol"} & set(self.compilers):
            with self.subTest(c):
                r = self.call("run_cobol", source=main, compiler=c,
                              modules=[{"source": sub}])
                self.assertEqual(r["stdout"], "from sub\n")


class Running(Real):
    def test_every_compiler(self):
        """TC-EXEC-001"""
        for c in self.complete:
            with self.subTest(c):
                r = self.call("run_cobol", path="payroll.cbl", compiler=c)
                self.assertEqual((r["stdout"], r["exit_code"],
                                  r.get("stderr")), (PAID, 0, None))

    def test_ferrobol_with_a_copybook(self):
        """TC-EXEC-007"""
        if "ferrobol" not in self.compilers:
            return  # make e2e-container always has it
        source = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. FLAGS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
           COPY PAYREC.
       PROCEDURE DIVISION.
           MOVE "Y" TO PAY-FLAG.
           DISPLAY "FLAG " PAY-FLAG.
           STOP RUN.
"""
        r = self.call("run_cobol", compiler="ferrobol", copybooks=COPYBOOKS,
                      source=source)
        self.assertEqual((r["stdout"], r["exit_code"], r.get("stderr")),
                         ("FLAG Y\n", 0, None))

    def test_a_mistake_names_its_line(self):
        """TC-EXEC-002"""
        r = self.call("run_cobol", path="stock.cbl")
        self.assertEqual(r["exit_code"], 1)
        self.assertIn("stock.cbl:29: error: subscript of 'WS-DAY' out of"
                      " bounds: 8", r["stderr"])

    def test_an_endless_loop_is_stopped(self):
        """TC-EXEC-003"""
        start = time.monotonic()
        r = self.call("run_cobol", timeout_seconds=1, source=HELLO
                      % "PERFORM UNTIL 1 = 2 CONTINUE END-PERFORM")
        self.assertIn("still running after 1 second", r["stopped"])
        self.assertLess(time.monotonic() - start, 15)

    def test_input_and_files(self):
        """TC-EXEC-004"""
        source = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. COPYIT.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT INF ASSIGN "in.txt" ORGANIZATION LINE SEQUENTIAL.
           SELECT OUTF ASSIGN "out.txt" ORGANIZATION LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD  INF.
       01  IN-REC              PIC X(20).
       FD  OUTF.
       01  OUT-REC             PIC X(20).
       WORKING-STORAGE SECTION.
       01  WS-WHO              PIC X(10).
       PROCEDURE DIVISION.
           ACCEPT WS-WHO.
           OPEN INPUT INF OUTPUT OUTF.
           READ INF.
           STRING WS-WHO DELIMITED BY SPACE " " IN-REC
                  DELIMITED BY SIZE INTO OUT-REC.
           WRITE OUT-REC.
           CLOSE INF OUTF.
           STOP RUN.
"""
        r = self.call("run_cobol", source=source, stdin="ada\n",
                      files={"in.txt": "was here\n"})
        self.assertEqual(r["files"], {"out.txt": "ada was here\n"})

    def test_paths_outside_are_refused(self):
        """TC-EXEC-005"""
        self.refuse("/etc/passwd", "run_cobol", path="/etc/passwd")

    def test_cancelling_leaves_the_server_working(self):
        """TC-EXEC-006"""
        ident = self.client.start("tools/call", name="run_cobol", arguments={
            "timeout_seconds": 60, "source": HELLO
            % "PERFORM UNTIL 1 = 2 CONTINUE END-PERFORM"})
        time.sleep(3)
        self.client.send({"method": "notifications/cancelled",
                          "params": {"requestId": ident}})
        start = time.monotonic()
        self.assertEqual(self.call("run_cobol", path="payroll.cbl")
                         ["stdout"], PAID)
        self.assertLess(time.monotonic() - start, 30)
        self.assertIn("Running", [n.get("message")
                                  for n in self.client.notes])

    def test_compilers_agree(self):
        """TC-DIFF-001"""
        r = self.call("compare_cobol_compilers", path="payroll.cbl")
        self.assertTrue(r["agree"])
        self.assertEqual([e["compiler"] for e in r["results"]
                          if e.get("stdout") == PAID], self.complete)
        # ferrobol has no edited pictures yet, and that isn't a disagreement
        self.assertEqual(r.get("rejected_by", []),
                         [c for c in self.compilers if c == "ferrobol"])

    def test_compilers_disagree(self):
        """TC-DIFF-002"""
        r = self.call("compare_cobol_compilers", path="stock.cbl",
                      compilers=["gnucobol", "cobol2rust"])
        self.assertFalse(r["agree"])
        self.assertEqual(r["first_difference"]["output_line"], 2)
        self.assertIsNone(r["first_difference"]["gnucobol"])


class Looking(Real):
    def test_unit_tests_with_coverage(self):
        """TC-UNIT-001"""
        r = self.call("test_cobol", path="payroll.cbl", coverage=True,
                      suite_path="payroll.cut")
        self.assertEqual((r["passed"], r["failed"]), (2, 0))
        self.assertEqual(r["coverage"]["lines"], "7 of 14")
        self.assertEqual(r["coverage"]["lines_not_run"],
                         [12, 13, 14, 15, 16, 17, 30])

    def test_a_failing_unit_test(self):
        """TC-UNIT-002"""
        suite = (EXAMPLES / "payroll.cut").read_text().replace("460", "461")
        r = self.call("test_cobol", path="payroll.cbl", suite=suite)
        self.assertEqual((r["passed"], r["failed"]), (1, 1))
        bad = [t for t in r["tests"] if t["result"] != "passed"][0]
        self.assertEqual(bad["name"], "overtime is time and a half")
        self.assertIn("461", str(bad))

    def test_lint(self):
        """TC-LINT-001"""
        r = self.call("lint_cobol", path="stock.cbl")
        self.assertEqual([(f["line"], f["check"]) for f in r["findings"]],
                         [(14, "cobprune/unused")])

    def test_what_could_not_be_checked_is_said(self):
        """TC-LINT-002"""
        r = self.call("lint_cobol", path="payroll.cbl")
        self.assertEqual(r["findings"], [])
        self.assertEqual([n["check"] for n in r["not_checked"]],
                         ["cobprune"])

    def test_outline(self):
        """TC-EXPL-001"""
        p, = self.call("explain_cobol", path="payroll.cbl")["programs"]
        self.assertEqual(p["never_run"], ["REPORT-YEAR"])
        self.assertEqual(p["paragraphs"][0]["performs"],
                         ["COMPUTE-PAY THRU COMPUTE-PAY-EXIT"])
        self.assertEqual(p["records"][0]["bytes"], 16)

    def test_one_field(self):
        """TC-EXPL-002"""
        f, = self.call("explain_cobol", path="payroll.cbl",
                       name="pay-gross")["found"]
        self.assertEqual([c["line"] for c in f["data"][0]["changed_at"]],
                         [20, 25])
        self.assertEqual((f["layout"][0]["offset"], f["layout"][0]["bytes"]),
                         (8, 7))

    def test_trace(self):
        """TC-TRACE-001"""
        r = self.call("trace_cobol_field", path="payroll.cbl",
                      field="PAY-GROSS")
        self.assertEqual([(c["line"], c["from"], c["to"])
                          for c in r["changes"]],
                         [(20, "0.00", "922.50"), (25, "922.50", "973.75")])


class Reducing(Real):
    def test_a_crash(self):
        """TC-REDUCE-001"""
        r = self.call("reduce_cobol", path="stock.cbl", problem="crash",
                      budget_seconds=20)
        before, after = r["lines"]
        self.assertEqual(before, 35)
        self.assertLess(after, 20)
        again = self.call("run_cobol", source=r["source"])
        self.assertRegex(again["stderr"], r"subscript of '.*' out of bounds")

    def test_a_rejected_program(self):
        """TC-REDUCE-002"""
        r = self.call("reduce_cobol", problem="rejected", budget_seconds=10,
                      source=STOCK.replace("INTO WS-LINE", "INTO WS-LYNE"))
        self.assertLess(r["lines"][1], 12)
        again = self.call("compile_cobol", source=r["source"])
        for d in again["diagnostics"]:
            if d["severity"] == "error":
                self.assertRegex(d["message"], "is not defined")

    def test_output(self):
        """TC-REDUCE-004"""
        r = self.call("reduce_cobol", path="payroll.cbl", problem="output",
                      match="973", budget_seconds=10)
        self.assertLess(r["lines"][1], r["lines"][0])
        self.assertIn("973", self.call("run_cobol", source=r["source"],
                                       copybooks=COPYBOOKS)["stdout"])

    def test_only_one_rejects(self):
        """TC-REDUCE-005"""
        # https://github.com/cobolverse/cobol2rust/issues/34
        r = self.call("reduce_cobol", problem="only_one_rejects",
                      copybooks=COPYBOOKS, budget_seconds=10,
                      source=PAYROLL.replace("Z(4)9.99", "-(5)9.99"))
        self.assertLess(r["lines"][1], 15)
        self.assertTrue(self.call("compile_cobol", source=r["source"],
                                  copybooks=COPYBOOKS)["compiles"])

    def test_nothing_to_reduce(self):
        """TC-REDUCE-003"""
        self.refuse("nothing to reduce", "reduce_cobol", path="payroll.cbl",
                    problem="crash")


if __name__ == "__main__":
    unittest.main()
