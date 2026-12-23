#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stop hook: if the working tree has changes and make validate hasn't
passed since the last one, ask Claude to run it (once) before stopping."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        event = {}
    if event.get("stop_hook_active"):
        return 0  # already reminded once; don't loop
    res = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                         capture_output=True, text=True)
    changed = [ln[3:] for ln in res.stdout.splitlines()
               if not ln[3:].startswith(("build/", "agent-runs/"))]
    if not changed:
        return 0
    newest = max((ROOT / p).stat().st_mtime for p in changed
                 if (ROOT / p).exists()) if changed else 0
    result = ROOT / "build/validate.json"
    ok = False
    if result.exists() and result.stat().st_mtime >= newest:
        try:
            ok = json.loads(result.read_text()).get("ok") is True
        except json.JSONDecodeError:
            ok = False
    if ok:
        return 0
    print(json.dumps({
        "decision": "block",
        "reason": ("Files changed since make validate last passed. Run make"
                   " validate (and make e2e if corn.py changed),"
                   " then make report, before finishing. If you"
                   " can't, say exactly what is unverified."),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
