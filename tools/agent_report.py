#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Agent run reports: a standard record of what an agent did in a task.

  make report AGENT="Claude Code" MODEL=claude-opus-5-5 TASK="..." \
       [ROLE=developer] [SPEC=specs/...] [APPROVALS="@iladin: label X"] \
       [LIMITATIONS="didn't run coverage; ..."]
      writes agent-runs/<date>-<slug>.json from git and build/ results
  tools/agent_report.py check [--base SHA] [FILES...]
      validates reports against schemas/agent-run.schema.json (CI runs it
      on every report a PR adds or changes)

What goes in, and from where (docs/OBSERVABILITY.md):
  agent, model, role, task    the environment variables above
  started_from                git merge-base with origin/main (or main)
  files_modified              git diff from there, plus untracked files
  commands                    build/agent-commands.jsonl, written by the
                              Claude Code hook (.claude/hooks/log_command.py)
  checks                      build/validate.json, build/test-results/
                              summary.json, build/mutation.json
  permissions                 COB_ALLOW_PROTECTED, if set
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "schemas/agent-run.schema.json"
RUNS = ROOT / "agent-runs"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True).stdout.strip()


def load_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def write() -> int:
    env = os.environ
    missing = [v for v in ("AGENT", "MODEL", "TASK") if not env.get(v)]
    if missing:
        print("report: set " + ", ".join(missing) + ', e.g. make report'
              ' AGENT="Claude Code" MODEL=claude-opus-5-5 TASK="fix ..."')
        return 2
    base = ""
    for ref in ("origin/main", "main"):
        base = git("merge-base", "HEAD", ref)
        if base:
            break
    base = base or git("rev-parse", "HEAD")
    files = set(git("diff", "--name-only", base).splitlines())
    files |= set(git("ls-files", "--others", "--exclude-standard")
                 .splitlines())
    files = sorted(f for f in files if f and not f.startswith("agent-runs/"))

    log = ROOT / "build/agent-commands.jsonl"
    commands, source = [], "none"
    if log.exists():
        commands = [json.loads(line) for line in log.read_text().splitlines()
                    if line.strip()]
        source = "hook-log"

    mutation = load_json(ROOT / "build/mutation.json")
    if mutation:
        mutation = {k: mutation[k] for k in ("score", "min_score", "counts")}
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    report = {
        "schema": "agent-run/1",
        "agent": {"name": env["AGENT"], "model": env["MODEL"],
                  "role": env.get("ROLE", "developer")},
        "task": {"summary": env["TASK"]},
        "started_from": base,
        "head_at_report": git("rev-parse", "HEAD"),
        "files_modified": files,
        "commands": commands,
        "commands_source": source,
        "checks": {"validate": load_json(ROOT / "build/validate.json"),
                   "tests": load_json(ROOT / "build/test-results/summary.json"),
                   "mutation": mutation},
        "permissions": (["COB_ALLOW_PROTECTED=1"]
                        if env.get("COB_ALLOW_PROTECTED") == "1" else []),
        "approvals": [{"by": a.split(":", 1)[0].strip(),
                       "for": a.split(":", 1)[1].strip()}
                      for a in env.get("APPROVALS", "").split(";")
                      if ":" in a],
        "limitations": [x.strip() for x in env.get("LIMITATIONS", "")
                        .split(";") if x.strip()],
        "written_at": now.isoformat().replace("+00:00", "Z"),
    }
    for key in ("SESSION",):
        if env.get(key):
            report["agent"]["session"] = env[key]
    for key, field in (("SPEC", "spec"), ("ISSUE", "issue"),
                       ("REQUESTED_BY", "requested_by")):
        if env.get(key):
            report["task"][field] = env[key]
    errors = validate(report)
    if errors:
        for e in errors:
            print(f"report: {e}")
        return 1
    slug = re.sub(r"[^a-z0-9]+", "-", env["TASK"].lower()).strip("-")[:40]
    RUNS.mkdir(exist_ok=True)
    path = RUNS / f"{now:%Y-%m-%d}-{slug}.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    v = report["checks"]["validate"]
    print(f"report: wrote {path.relative_to(ROOT)} ({len(files)} files,"
          f" {len(commands)} commands logged, validate"
          f" {'ok' if v and v.get('ok') else 'NOT passed'})")
    if not (v and v.get("ok")):
        print("report: make validate hasn't passed; say why in the PR, or run"
              " it and write the report again.")
    return 0


def validate(report: dict) -> list[str]:
    import jsonschema
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text()))
    return [f"{'/'.join(map(str, e.absolute_path)) or '(top)'}: {e.message}"
            for e in validator.iter_errors(report)]


def check(base: str | None, files: list[str]) -> int:
    if base:
        files = [f for f in git("diff", "--name-only", "--diff-filter=AM",
                                f"{base}...HEAD").splitlines()
                 if f.startswith("agent-runs/") and f.endswith(".json")]
    elif not files:
        files = [p.relative_to(ROOT).as_posix()
                 for p in sorted(RUNS.glob("*.json"))]
    bad = 0
    for f in files:
        data = load_json(ROOT / f)
        errors = ["not valid JSON"] if data is None else validate(data)
        for e in errors:
            print(f"{f}: {e}")
        bad += bool(errors)
    if bad:
        print(f"agent reports: {bad} invalid")
        return 1
    print(f"agent reports: ok ({len(files)} checked)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("write")
    c = sub.add_parser("check")
    c.add_argument("--base")
    c.add_argument("files", nargs="*")
    args = ap.parse_args(argv)
    if args.cmd == "write":
        return write()
    return check(args.base, args.files)


if __name__ == "__main__":
    sys.exit(main())
