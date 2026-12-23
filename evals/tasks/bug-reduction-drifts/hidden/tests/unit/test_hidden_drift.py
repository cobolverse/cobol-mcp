# SPDX-License-Identifier: MIT
"""TC-RED-001, for the grader: examine() with a stand-in compiler."""

import unittest
from unittest import mock

from cobol_mcp import compilers, reduce


def question(**more):
    return {"problem": "rejected", "compilers": ["gnucobol"], "stdin": "",
            "run_seconds": 5, **more}


class Drift(unittest.TestCase):
    def ask(self, q, *messages):
        b = compilers.Build(False, [{"severity": "error", "line": 1,
                                     "message": m} for m in messages])
        with mock.patch.object(compilers, "build", lambda *a, **k: b):
            return reduce.examine(None, q)

    def test_drift(self):
        missing, own = "'WS-LYNE' is not defined", "'WS-B' is not numeric"
        q = question()
        shows, facts = self.ask(q, missing, own)
        self.assertTrue(shows)
        q = {**q, **{k: v for k, v in facts.items() if k != "saw"}}
        self.assertTrue(self.ask(q, "'A' is not defined")[0])
        self.assertTrue(self.ask(q, "'A' is not numeric",
                                 "'A' is not defined")[0])
        self.assertFalse(self.ask(q, "PROGRAM-ID header missing",
                                  "'A' is not defined")[0])


if __name__ == "__main__":
    unittest.main()
