#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check GitHub Actions workflows for the supply-chain and permission rules.

  WF001 every workflow sets top-level `permissions:` (least privilege)
  WF002 no `permissions: write-all`
  WF003 every third-party action is pinned to a full commit SHA, with the
        version in a comment: `uses: owner/repo@<40 hex> # v1.2.3`
  WF004 docker:// actions are pinned by digest (@sha256:...)
  WF005 no `pull_request_target` (it runs untrusted code with secrets)
  WF006 no `${{ github.event.* }}` text interpolated into `run:` scripts
        (script injection); pass it through `env:` instead
  WF007 actions/checkout sets `persist-credentials: false`

zizmor (security.yml) checks much more; this runs offline in make lint.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
INJECTABLE = re.compile(r"\$\{\{\s*github\.(event\.|head_ref)", re.I)


def check_file(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) \
        else str(path)
    errors = []
    doc = yaml.safe_load(text) or {}
    # PyYAML reads the key `on` as True.
    triggers = doc.get("on", doc.get(True, {}))
    if "permissions" not in doc:
        errors.append(f"{rel}: WF001 no top-level permissions; start from"
                      " `permissions: {contents: read}`")
    for where, perms in [("top", doc.get("permissions"))] + [
            (name, job.get("permissions"))
            for name, job in (doc.get("jobs") or {}).items()]:
        if perms == "write-all":
            errors.append(f"{rel}: WF002 {where}: permissions write-all")
    if isinstance(triggers, dict) and "pull_request_target" in triggers \
            or triggers == "pull_request_target":
        errors.append(f"{rel}: WF005 pull_request_target runs untrusted code"
                      " with this repository's secrets; use pull_request")

    lines = text.splitlines()
    for n, line in enumerate(lines, start=1):
        m = re.match(r"^\s*-?\s*uses:\s*([^\s#]+)\s*(#.*)?$", line)
        if not m:
            continue
        ref, comment = m.group(1).strip("'\""), m.group(2)
        if ref.startswith("./"):
            continue
        if ref.startswith("docker://"):
            if "@sha256:" not in ref:
                errors.append(f"{rel}:{n}: WF004 {ref} not pinned by digest")
            continue
        if not PINNED.match(ref):
            errors.append(f"{rel}:{n}: WF003 {ref} is not pinned to a commit"
                          " SHA. Use owner/repo@<sha> # vX.Y.Z (git"
                          " ls-remote --tags https://github.com/owner/repo)")
        elif not comment or not re.search(r"v?\d", comment):
            errors.append(f"{rel}:{n}: WF003 {ref}: add the version as a"
                          " comment (# v1.2.3) so Dependabot and people can"
                          " read it")
        if ref.startswith("actions/checkout@"):
            block = "\n".join(lines[n:n + 6])
            if "persist-credentials: false" not in block:
                errors.append(f"{rel}:{n}: WF007 checkout without"
                              " persist-credentials: false leaves the token"
                              " in .git/config for later steps")

    for name, job in (doc.get("jobs") or {}).items():
        for i, step in enumerate(job.get("steps") or []):
            run = step.get("run") if isinstance(step, dict) else None
            if run and INJECTABLE.search(run):
                errors.append(f"{rel}: WF006 job {name} step {i + 1}"
                              f" ({step.get('name', 'unnamed')}): github.event"
                              " text in run:. Pass it in env: and use $VAR")
    return errors


def main(argv: list[str] | None = None) -> int:
    paths = [Path(p) for p in (argv if argv is not None else sys.argv[1:])]
    if not paths:
        paths = sorted((ROOT / ".github/workflows").glob("*.y*ml"))
    errors = [e for p in paths for e in check_file(p)]
    for e in errors:
        print(f"workflows: {e}")
    if errors:
        print(f"workflows: {len(errors)} problem(s)")
        return 1
    print(f"workflows: ok ({len(paths)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
