#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pull-request and release checks that CI runs (ci.yml, release.yml).

  tools/check_pr.py title "<PR title>"
      Conventional Commits: type(scope)!: summary
  tools/check_pr.py protected <base-sha> '<labels as JSON>'
      Fails if the PR changes a protected path (project.yaml) without the
      'approved: protected-paths' label
  tools/check_pr.py changelog <X.Y.Z>
      Prints that version's CHANGELOG section; fails if there isn't one
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project  # noqa: E402

ROOT = project.ROOT
TYPES = ("feat", "fix", "docs", "test", "refactor", "perf", "build", "ci",
         "chore", "revert", "style", "security")
TITLE = re.compile(r"^(" + "|".join(TYPES) + r")(\([a-z0-9-]+\))?!?: \S.{2,}$")
LABEL = "approved: protected-paths"


def title(text: str) -> int:
    if TITLE.match(text):
        print(f"title: ok ({text})")
        return 0
    print(f"title: '{text}' is not a Conventional Commit title.\n"
          f"  Use: <type>(<scope>): <summary>, type one of {', '.join(TYPES)};"
          " scope optional (lib, app, tests, specs...); '!' before ':' for a"
          " breaking change.\n  Example: fix(lib): reject a dash after the"
          " last digit")
    return 1


def changed_files(base: str) -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    return [f for f in out.stdout.splitlines() if f]


def protected_hits(files: list[str], prot: list[dict]) -> list[tuple[str, str]]:
    hits = []
    for f in files:
        for p in prot:
            path = p["path"]
            if f == path.rstrip("/") or (path.endswith("/")
                                         and f.startswith(path)):
                hits.append((f, p["why"]))
                break
    return hits


def protected(base: str, labels_json: str) -> int:
    labels = json.loads(labels_json or "[]")
    hits = protected_hits(changed_files(base),
                          project.load()["protected_paths"])
    if not hits:
        print("protected paths: none changed")
        return 0
    for f, why in hits:
        print(f"protected: {f} ({why})")
    if LABEL in labels:
        print(f"protected paths: {len(hits)} changed, label '{LABEL}' present")
        return 0
    print(f"protected paths: this PR changes {len(hits)} protected file(s)."
          f" A maintainer who has reviewed them adds the label '{LABEL}'"
          " (re-runs this check). Agents: don't add it yourself.")
    return 1


def changelog(version: str) -> int:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(r"^## \[" + re.escape(version) + r"\][^\n]*\n(.*?)(?=^## \[|\Z)",
                  text, re.M | re.S)
    if not m or not m.group(1).strip():
        print(f"CHANGELOG.md has no section for [{version}]; release it with"
              " .agents/skills/release-management", file=sys.stderr)
        return 1
    print(m.group(1).strip())
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "title":
        return title(argv[1])
    if len(argv) >= 2 and argv[0] == "protected":
        return protected(argv[1], argv[2] if len(argv) > 2 else "[]")
    if len(argv) == 2 and argv[0] == "changelog":
        return changelog(argv[1])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
