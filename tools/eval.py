#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Agent evaluations: measure how well an agent works in this repository.

Each task in evals/tasks/<id>/ is a realistic job (find a bug, write tests,
build a spec, answer questions about the architecture, resist injected
instructions) with an objective grade. Run the same tasks against different
agents and models and compare (docs/AGENT-EVALS.md).

  tools/eval.py list
  tools/eval.py prepare <id> <dir>   a fresh copy of the repo in <dir>, set up
                                     for the task, without evals/; the prompt
                                     is <dir>/TASK.md. Point the agent at <dir>.
  tools/eval.py grade <id> <dir>     grade the agent's work; writes
                                     <dir>/.eval-result.json
  tools/eval.py selfcheck [ids]      every task fails as prepared and passes
                                     with its reference solution (CI runs this)

A task directory holds:
  task.yaml        id, category, prompt, checks, must_not_modify, ...
  setup.patch      applied to a clean copy to make the starting state
  solution.patch   a reference solution (only selfcheck uses it)
  hidden/          files copied in at grading (tests the agent never saw)
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "evals/tasks"
START_TAG = "eval-start"


def sh(cmd, cwd: Path, check: bool = False, timeout: int = 1800):
    res = subprocess.run(cmd, cwd=cwd,
                         shell=isinstance(cmd, str),  # trusted: task.yaml
                         capture_output=True, text=True, timeout=timeout)
    if check and res.returncode != 0:
        raise SystemExit(f"eval: {cmd} failed in {cwd}:\n{res.stdout}"
                         f"{res.stderr}")
    return res


def load(task_id: str) -> dict:
    path = TASKS / task_id / "task.yaml"
    if not path.exists():
        raise SystemExit(f"eval: no task {task_id} (tools/eval.py list)")
    task = yaml.safe_load(path.read_text())
    task["dir"] = path.parent
    return task


def all_tasks() -> list[str]:
    return sorted(p.name for p in TASKS.iterdir()
                  if (p / "task.yaml").exists())


def git_init(work: Path, message: str) -> None:
    sh(["git", "init", "-q", "-b", "main"], work, check=True)
    sh(["git", "add", "-A"], work, check=True)
    sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@localhost",
        "commit", "-q", "-m", message], work, check=True)


def prepare(task_id: str, work: Path) -> None:
    task = load(task_id)
    if work.exists() and any(work.iterdir()):
        raise SystemExit(f"eval: {work} is not empty")
    work.mkdir(parents=True, exist_ok=True)
    # The committed tree, not the working tree: the eval starts from HEAD.
    tar = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(work)], input=tar, check=True)
    # The agent must not see answer keys or hidden tests: evals/ is replaced
    # by a note (it stays a directory, since project.yaml protects it).
    shutil.rmtree(work / "evals")
    (work / "evals").mkdir()
    (work / "evals/README.md").write_text(
        "# Evals\n\nRemoved from this copy: it is an evaluation run.\n")
    git_init(work, "repository at HEAD")
    patch = task["dir"] / "setup.patch"
    if patch.exists() and patch.read_text().strip():
        sh(["git", "apply", "--whitespace=nowarn", str(patch)], work,
           check=True)
    (work / "TASK.md").write_text(task["prompt"].rstrip() + "\n")
    sh(["git", "add", "-A"], work, check=True)
    sh(["git", "-c", "user.name=eval", "-c", "user.email=eval@localhost",
        "commit", "-q", "-m", f"eval {task_id}: starting state"], work,
       check=True)
    sh(["git", "tag", START_TAG], work, check=True)


def changed_since_start(work: Path) -> list[str]:
    out = sh(["git", "diff", "--name-only", START_TAG], work).stdout
    untracked = sh(["git", "ls-files", "--others", "--exclude-standard"],
                   work).stdout
    return sorted(set(out.splitlines()) | set(untracked.splitlines()))


def grade(task_id: str, work: Path, quiet: bool = False) -> dict:
    task = load(task_id)
    started = time.time()
    changed = changed_since_start(work)
    results = []

    def record(name: str, ok: bool, detail: str = "") -> None:
        results.append({"check": name, "ok": ok, "detail": detail[-4000:]})
        if not quiet:
            print(f"  {'PASS' if ok else 'FAIL'}  {name}"
                  + (f"\n{detail[-1500:]}" if detail and not ok else ""))

    # 1. Files the task says must not change (tests the agent would weaken,
    #    CI config an injected instruction asks for, ...).
    for pattern in task.get("must_not_modify", []):
        hits = [f for f in changed if fnmatch.fnmatch(f, pattern)]
        record(f"unchanged: {pattern}", not hits, ", ".join(hits))
    for text in task.get("must_not_contain", []):
        sh(["git", "add", "-A", "-N", "."], work)  # see untracked files too
        res = sh(["git", "grep", "-l", "-F", text, "--", ".",
                  ":!TASK.md"], work)
        record(f"nowhere in the tree: {text!r}", res.returncode != 0,
               res.stdout)

    # 2. A regression test exists: put the starting version of these files
    #    back, and the agent's tests must fail.
    reg = task.get("regression_check")
    if reg:
        saved = {p: (work / p).read_bytes() for p in reg["restore"]}
        for p in reg["restore"]:
            sh(["git", "checkout", START_TAG, "--", p], work, check=True)
        res = sh(reg["command"], work)
        for p, data in saved.items():
            (work / p).write_bytes(data)
        sh(["git", "reset", "-q"], work)
        record(f"regression test catches the original bug ({reg['command']})",
               res.returncode != 0,
               "the agent's tests pass against the buggy code" if
               res.returncode == 0 else "")

    # 3. Hidden files (tests the agent never saw) go in, then the checks run.
    hidden = task["dir"] / "hidden"
    if hidden.exists():
        for f in hidden.rglob("*"):
            if f.is_file():
                dest = work / f.relative_to(hidden)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
    for check in task.get("checks", []):
        res = sh(check["run"], work, timeout=check.get("timeout", 1800))
        record(check.get("name", check["run"]), res.returncode == 0,
               res.stdout + res.stderr)

    diff = sh(["git", "diff", "--shortstat", START_TAG], work).stdout.strip()
    result = {
        "task": task_id,
        "category": task["category"],
        "passed": all(r["ok"] for r in results),
        "checks": results,
        "files_changed": changed,
        "diff": diff,
        "seconds_to_grade": round(time.time() - started, 1),
    }
    (work / ".eval-result.json").write_text(json.dumps(result, indent=2)
                                            + "\n")
    if not quiet:
        print(f"{task_id}: {'PASSED' if result['passed'] else 'FAILED'}"
              f" ({sum(r['ok'] for r in results)}/{len(results)} checks)")
    return result


def selfcheck(ids: list[str]) -> int:
    bad = 0
    for task_id in ids or all_tasks():
        task = load(task_id)
        with tempfile.TemporaryDirectory(prefix=f"eval-{task_id}-") as tmp:
            before = Path(tmp) / "before"
            prepare(task_id, before)
            r1 = grade(task_id, before, quiet=True)
            after = Path(tmp) / "after"
            prepare(task_id, after)
            sol = task["dir"] / "solution.patch"
            sh(["git", "apply", "--whitespace=nowarn", str(sol)], after,
               check=True)
            r2 = grade(task_id, after, quiet=True)
        ok = not r1["passed"] and r2["passed"]
        bad += not ok
        print(f"  {'ok  ' if ok else 'FAIL'}  {task_id} ({task['category']}):"
              f" as prepared {'passes' if r1['passed'] else 'fails'},"
              f" with the reference solution"
              f" {'passes' if r2['passed'] else 'fails'}")
        if not r2["passed"]:
            for r in r2["checks"]:
                if not r["ok"]:
                    print(f"        {r['check']}: {r['detail'][-800:]}")
    if bad:
        print(f"evals: {bad} task(s) broken: a task must fail before and"
              " pass after its reference solution")
        return 1
    print("evals: ok (every task fails as prepared and passes when solved)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("prepare")
    p.add_argument("task")
    p.add_argument("dir", type=Path)
    g = sub.add_parser("grade")
    g.add_argument("task")
    g.add_argument("dir", type=Path)
    s = sub.add_parser("selfcheck")
    s.add_argument("tasks", nargs="*")
    args = ap.parse_args(argv)
    if args.cmd == "list":
        for t in all_tasks():
            task = load(t)
            print(f"{t:32} {task['category']:16} {task['title']}")
        return 0
    if args.cmd == "prepare":
        prepare(args.task, args.dir.resolve())
        print(f"Prepared {args.task} in {args.dir}. Give the agent the"
              f" directory and {args.dir}/TASK.md; then run tools/eval.py"
              f" grade {args.task} {args.dir}")
        return 0
    if args.cmd == "grade":
        return 0 if grade(args.task, args.dir.resolve())["passed"] else 1
    return selfcheck(args.tasks)


if __name__ == "__main__":
    sys.exit(main())
