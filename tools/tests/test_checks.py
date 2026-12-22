# SPDX-License-Identifier: MIT
"""Tests for the checks themselves. A check that can't fail is decoration,
so each test here plants a violation and expects the check to catch it."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_architecture  # noqa: E402
import check_pr  # noqa: E402
import check_specs  # noqa: E402
import check_workflows  # noqa: E402
import house_style  # noqa: E402
import project  # noqa: E402


class RepoCopy(unittest.TestCase):
    """A scratch copy of the repository's sources and project.yaml."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cobol-mcp-checks-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        for item in ("cobol_mcp", "site", "tests", "schemas", "docs", "specs",
                     "project.yaml"):
            src = ROOT / item
            if src.is_dir():
                shutil.copytree(src, self.tmp / item)
            else:
                shutil.copy2(src, self.tmp / item)
        self.data = project.load(self.tmp)

    def append_to(self, rel: str, text: str):
        path = self.tmp / rel
        path.write_text(path.read_text() + text)


class ArchitectureTest(RepoCopy):
    def errors(self):
        return "\n".join(check_architecture.check(self.tmp, self.data)[0])

    def test_clean_tree_passes(self):
        self.assertEqual(self.errors(), "")

    def test_the_server_importing_the_site_is_caught(self):
        self.append_to("cobol_mcp/runner.py", "\nimport build\n")
        errs = self.errors()
        self.assertIn("server depends on site", errs)
        self.assertIn("server cannot depend on *", errs)

    def test_a_package_is_caught(self):
        self.append_to("cobol_mcp/runner.py", "\nfrom yaml import safe_load\n")
        self.assertIn("yaml is not in the standard library", self.errors())

    def test_file_outside_components_is_caught(self):
        (self.tmp / "helper.py").write_text("X = 1\n")
        self.assertIn("helper.py: belongs to no component", self.errors())

    def test_cycle_detection(self):
        self.assertEqual(check_architecture.find_cycle(
            {"a": {"b"}, "b": {"c"}, "c": {"a"}}), ["a", "b", "c", "a"])
        self.assertIsNone(check_architecture.find_cycle({"a": {"b"},
                                                         "b": set()}))


class SpecsTest(RepoCopy):
    def errors(self):
        return "\n".join(check_specs.check(self.tmp)[0])

    def test_clean_tree_passes(self):
        self.assertEqual(self.errors(), "")

    def test_a_case_without_a_test_and_a_test_without_a_case(self):
        new = "TC-NEW" + "-001"
        self.append_to("specs/implemented/cobol-mcp/TEST-CASES.md",
                       f"\n| {new} | new | works |\n")
        self.assertIn(f"{new} has no test", self.errors())
        self.append_to("tests/unit/test_parts.py", "\n# TC-NEW" "-002\n")
        self.assertIn("claims TC-NEW" "-002, which no spec", self.errors())


class StyleTest(unittest.TestCase):
    def rules(self, text: str, name: str = "x.py"):
        return {rule for _, rule, _ in house_style.lint(Path(name), text)}

    def test_clean(self):
        self.assertEqual(self.rules("import os\nprint(os.sep)\n"), set())

    def test_each_rule_fires(self):
        for rule, text in {
                "ST001": "x = 1 \n",
                "ST002": "x = 1\n\n",
                "ST003": "x = '" + "y" * 100 + "'\n",
                "ST004": "import os\n",
                "ST005": "try:\n    x = 1\nexcept:\n    x = 2\n",
                "ST006": "run('ls', shell=True)\n"}.items():
            self.assertEqual(self.rules(text), {rule}, text)
        self.assertEqual(self.rules("def f(:\n"), {"ST004"})
        self.assertEqual(self.rules(" " * 70 + "MOVE\n", "x.cbl"), {"ST003"})

    def test_formatter(self):
        self.assertEqual(house_style.formatted("a\t \r\nb  \n\n\n"),
                         "a\nb\n")


class WorkflowTest(unittest.TestCase):
    def check(self, text: str):
        with tempfile.NamedTemporaryFile("w", suffix=".yml",
                                         delete=False) as f:
            f.write(text)
        try:
            return "\n".join(check_workflows.check_file(Path(f.name)))
        finally:
            os.unlink(f.name)

    def test_repo_workflows_pass(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(check_workflows.main([]), 0)

    def test_violations(self):
        errs = self.check(
            "on: pull_request_target\n"
            "jobs:\n  a:\n    runs-on: x\n    steps:\n"
            "      - uses: actions/checkout@v4\n"
            "      - run: echo ${{ github.event.pull_request.title }}\n")
        for rule in ("WF001", "WF003", "WF005", "WF006", "WF007"):
            self.assertIn(rule, errs)


class PullRequestTest(unittest.TestCase):
    def test_titles(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(check_pr.title("fix(lib): reject a dash"), 0)
            self.assertEqual(check_pr.title("feat!: drop VALIDATE op"), 0)
            self.assertEqual(check_pr.title("Fixed stuff"), 1)
            self.assertEqual(check_pr.title("fix: x"), 1)

    def test_protected_paths(self):
        prot = project.load()["protected_paths"]
        hits = check_pr.protected_hits(
            [".github/workflows/ci.yml", "cobol_mcp/tools.py",
             "project.yaml", "tools/eval.py"], prot)
        self.assertEqual([f for f, _ in hits],
                         [".github/workflows/ci.yml", "project.yaml",
                          "tools/eval.py"])


class GuardHookTest(unittest.TestCase):
    def run_guard(self, event: dict, allow: bool = False) -> int:
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)}
        env.pop("COB_ALLOW_PROTECTED", None)
        if allow:
            env["COB_ALLOW_PROTECTED"] = "1"
        return subprocess.run([sys.executable,
                               str(ROOT / ".claude/hooks/guard.py")],
                              input=json.dumps(event), text=True, env=env,
                              capture_output=True).returncode

    def test_blocks_protected_edit(self):
        ev = {"tool_name": "Edit", "tool_input": {
            "file_path": str(ROOT / ".github/workflows/ci.yml")}}
        self.assertEqual(self.run_guard(ev), 2)
        self.assertEqual(self.run_guard(ev, allow=True), 0)

    def test_allows_source_edit(self):
        ev = {"tool_name": "Write", "tool_input": {
            "file_path": str(ROOT / "cobol_mcp/tools.py")}}
        self.assertEqual(self.run_guard(ev), 0)

    def test_blocks_shell_writes(self):
        ev = {"tool_name": "Bash", "tool_input": {
            "command": "sed -i 's/cars/cats/' project.yaml"}}
        self.assertEqual(self.run_guard(ev), 2)
        ev = {"tool_name": "Bash", "tool_input": {"command": "cat project.yaml"}}
        self.assertEqual(self.run_guard(ev), 0)


if __name__ == "__main__":
    unittest.main()
