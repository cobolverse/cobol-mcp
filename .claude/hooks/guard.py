#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""PreToolUse hook: stop Claude Code changing protected paths.

project.yaml lists protected_paths (workflows, rulesets, CODEOWNERS, the
checks, the evals...). An edit to one of them, or a shell command that
writes to one, is refused unless the person started the session with
COB_ALLOW_PROTECTED=1. Exit code 2 tells Claude Code to block the call and
show the message to the model.

This is a seatbelt, not a lock: CI (protected-paths check, CODEOWNERS) is the
enforcement. It exists so an agent stops and asks instead of finding out in CI.
"""

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))
WRITES = re.compile(r"(>>?|\btee\b|\bsed\s+-i|\bmv\b|\bcp\b|\brm\b|\btruncate\b|"
                    r"\bchmod\b|\bgit\s+(checkout|restore)\b|\bpatch\b|\bln\b)")


def protected() -> list[str]:
    try:
        import yaml
        data = yaml.safe_load((ROOT / "project.yaml").read_text())
        return [p["path"] for p in data.get("protected_paths", [])]
    except Exception:  # fail closed on the paths that matter most
        return [".github/workflows/", ".github/rulesets/", ".github/CODEOWNERS",
                ".claude/", "project.yaml", "tools/", "evals/"]


def hits(path: str, prot: list[str]) -> str | None:
    try:
        rel = Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None
    for p in prot:
        if rel == p.rstrip("/") or (p.endswith("/") and rel.startswith(p)):
            return p
    return None


def main() -> int:
    if os.environ.get("COB_ALLOW_PROTECTED") == "1":
        return 0
    event = json.load(sys.stdin)
    tool = event.get("tool_name", "")
    args = event.get("tool_input", {}) or {}
    prot = protected()
    found = None
    if tool == "Bash":
        cmd = args.get("command", "")
        if WRITES.search(cmd):
            for p in prot:
                if p.rstrip("/") in cmd:
                    found = p
                    break
    else:
        path = args.get("file_path") or args.get("notebook_path") or ""
        found = hits(path, prot) if path else None
    if found:
        print(f"Blocked: {found} is a protected path (project.yaml:"
              " protected_paths). Changing it needs the person's explicit"
              " approval. Stop and ask them; if they agree, they restart the"
              " session with COB_ALLOW_PROTECTED=1, and the PR will need the"
              " 'approved: protected-paths' label.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
