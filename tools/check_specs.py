#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check specs/ and its traceability to tests/ (specs/README.md says why).

Fails when a spec folder is missing a file, its front matter is wrong for
its folder, an implemented spec wasn't approved, a test case in an
implemented spec has no test, a test names a case no spec defines, or an
interface in project.yaml has no implemented spec.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project  # noqa: E402

FILES = ("SPEC.md", "DESIGN.md", "TEST-CASES.md", "IMPLEMENTATION.md")
FOLDER_STATUS = {"proposed": {"proposed", "approved"},
                 "implemented": {"implemented"}}
TEST_SUFFIXES = {".cut", ".cbl", ".cob", ".cpy", ".txt", ".sh", ".py"}


def front_matter(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return yaml.safe_load(m.group(1)) if m else None


def check(root: Path) -> tuple[list[str], dict]:
    data = project.load(root)
    pattern = re.compile(r"\b" + data["specs"]["test_case_pattern"] + r"\b")
    errors: list[str] = []
    specs = {}
    for folder, allowed in FOLDER_STATUS.items():
        base = root / data["specs"]["root"] / folder
        for d in sorted(p for p in base.iterdir() if p.is_dir()) \
                if base.exists() else []:
            rel = d.relative_to(root).as_posix()
            for f in FILES:
                if not (d / f).exists():
                    errors.append(f"{rel}: missing {f} (copy it from"
                                  " specs/_template/)")
            if not (d / "SPEC.md").exists():
                continue
            fm = front_matter(d / "SPEC.md")
            if not isinstance(fm, dict):
                errors.append(f"{rel}/SPEC.md: no front matter (--- ... ---)")
                continue
            for key in ("id", "title", "status", "owner"):
                if not fm.get(key):
                    errors.append(f"{rel}/SPEC.md: front matter needs {key}")
            if fm.get("id") != d.name:
                errors.append(f"{rel}/SPEC.md: id is {fm.get('id')!r}, but"
                              f" the folder is {d.name!r}")
            status = fm.get("status")
            if status not in allowed:
                errors.append(f"{rel}/SPEC.md: status {status!r} in"
                              f" {folder}/; expected one of"
                              f" {sorted(allowed)}")
            if status in ("approved", "implemented") \
                    and not fm.get("approved_by"):
                errors.append(f"{rel}/SPEC.md: status {status} needs"
                              " approved_by: a human must approve a spec"
                              " before it is built")
            cases = set()
            tc = d / "TEST-CASES.md"
            if tc.exists():
                cases = set(pattern.findall(tc.read_text(encoding="utf-8")))
                if not cases:
                    errors.append(f"{rel}/TEST-CASES.md: no test case IDs")
            specs[fm.get("id", d.name)] = {"folder": folder,
                                           "status": status,
                                           "cases": cases,
                                           "path": rel,
                                           "interfaces":
                                               fm.get("interfaces") or []}

    claimed: dict[str, list[str]] = {}
    for f in sorted((root / "tests").rglob("*")):
        if f.is_file() and f.suffix in TEST_SUFFIXES:
            for case in pattern.findall(f.read_text(encoding="utf-8",
                                                    errors="replace")):
                claimed.setdefault(case, []).append(
                    f.relative_to(root).as_posix())

    defined = {c for s in specs.values() for c in s["cases"]}
    for sid, s in specs.items():
        if s["status"] != "implemented":
            continue
        for case in sorted(s["cases"]):
            if case not in claimed:
                errors.append(f"{s['path']}: {case} has no test. Write one"
                              " that names it, in tests/.")
    for case, where in sorted(claimed.items()):
        if case not in defined:
            errors.append(f"{where[0]}: claims {case}, which no spec"
                          " defines. Add it to the spec's TEST-CASES.md.")

    for itf in data.get("interfaces", []):
        spec_dir = Path(itf["spec"]).parent.name
        s = specs.get(spec_dir)
        if s is None or s["status"] != "implemented":
            errors.append(f"project.yaml: interface {itf['name']} points at"
                          f" {itf['spec']}, which isn't an implemented spec")
    return errors, specs


def main() -> int:
    errors, specs = check(project.ROOT)
    for e in errors:
        print(f"specs: {e}")
    if errors:
        print(f"specs: {len(errors)} problem(s)")
        return 1
    impl = [s for s in specs.values() if s["status"] == "implemented"]
    n = sum(len(s["cases"]) for s in impl)
    print(f"specs: ok ({len(specs)} specs, {len(impl)} implemented, {n} test"
          " cases, every one tested)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
