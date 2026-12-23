#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""PostToolUse hook: append each shell command Claude Code ran to
build/agent-commands.jsonl, which tools/agent_report.py puts in the run
report (docs/OBSERVABILITY.md). build/ is not committed."""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR", Path(__file__).resolve().parents[2]))


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    cmd = (event.get("tool_input") or {}).get("command")
    if not cmd:
        return 0
    resp = event.get("tool_response") or {}
    log = ROOT / "build/agent-commands.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "command": cmd[:2000],
            "interrupted": bool(resp.get("interrupted")) if isinstance(resp, dict) else False,
        }) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
