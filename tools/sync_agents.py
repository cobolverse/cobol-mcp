#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate Claude Code's copies of the agent roles and skills.

One source of truth per thing, so the tools can't disagree:

  .agents/skills/<name>/SKILL.md   ->  .claude/skills/<name>/SKILL.md
  .github/agents/<name>.agent.md   ->  .claude/agents/<name>.md

GitHub Copilot reads the sources; Claude Code reads the copies. The agent
files' `tools:` use GitHub's aliases (read, search, edit, execute, web,
agent) and are translated to Claude Code tool names.

  tools/sync_agents.py           write the copies
  tools/sync_agents.py --check   exit 1 if a copy is missing or stale
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TOOL_MAP = {
    "read": ["Read"],
    "search": ["Grep", "Glob"],
    "edit": ["Edit", "Write"],
    "execute": ["Bash"],
    "shell": ["Bash"],
    "web": ["WebFetch", "WebSearch"],
    "agent": ["Task"],
}
BANNER = ("<!-- Generated from {src} by tools/sync_agents.py."
          " Edit the source, then run make sync-agents. -->\n")


def split_front_matter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError("no front matter")
    return yaml.safe_load(m.group(1)) or {}, text[m.end():]


def expected() -> dict[Path, str]:
    out: dict[Path, str] = {}
    for skill in sorted((ROOT / ".agents/skills").glob("*/SKILL.md")):
        src = skill.relative_to(ROOT).as_posix()
        text = skill.read_text(encoding="utf-8")
        fm, body = split_front_matter(text)
        if fm.get("name") != skill.parent.name:
            raise SystemExit(f"{src}: name must be {skill.parent.name!r}")
        dest = ROOT / ".claude/skills" / skill.parent.name / "SKILL.md"
        head = text[:len(text) - len(body)]
        out[dest] = head + BANNER.format(src=src) + body
    for agent in sorted((ROOT / ".github/agents").glob("*.agent.md")):
        src = agent.relative_to(ROOT).as_posix()
        fm, body = split_front_matter(agent.read_text(encoding="utf-8"))
        tools: list[str] = []
        for alias in fm.get("tools", []):
            for t in TOOL_MAP.get(alias.lower(), [alias]):
                if t not in tools:
                    tools.append(t)
        name = agent.name[:-len(".agent.md")]
        head = yaml.safe_dump({"name": fm.get("name", name),
                               "description": fm["description"],
                               "tools": ", ".join(tools)},
                              sort_keys=False, width=1000)
        out[ROOT / ".claude/agents" / f"{name}.md"] = (
            f"---\n{head}---\n" + BANNER.format(src=src) + body)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    want = expected()
    stale = [p for p, text in want.items()
             if not p.exists() or p.read_text(encoding="utf-8") != text]
    managed = [ROOT / ".claude/skills", ROOT / ".claude/agents"]
    extra = [p for d in managed if d.exists() for p in d.rglob("*.md")
             if p not in want]
    if args.check:
        for p in stale:
            print(f"sync-agents: {p.relative_to(ROOT)} is missing or stale;"
                  " run make sync-agents (never edit it by hand)")
        for p in extra:
            print(f"sync-agents: {p.relative_to(ROOT)} has no source in"
                  " .agents/skills or .github/agents")
        if stale or extra:
            return 1
        print(f"sync-agents: ok ({len(want)} generated files current)")
        return 0
    for p in stale:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(want[p], encoding="utf-8")
        print(f"wrote {p.relative_to(ROOT)}")
    for p in extra:
        print(f"sync-agents: {p.relative_to(ROOT)} has no source; delete it")
    print(f"sync-agents: {len(want)} files, {len(stale)} updated")
    return 1 if extra else 0


if __name__ == "__main__":
    sys.exit(main())
