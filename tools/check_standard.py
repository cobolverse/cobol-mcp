#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check this repository against the cobolverse AI Repository Standard.

STANDARD.md says what each rule means; standard.yaml lists what's checked.
Each line of output is a rule ID and whether it holds.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import project  # noqa: E402

SPDX = re.compile(r"SPDX-License-Identifier:\s*([\w.+-]+)")


def front_matter(text: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return (yaml.safe_load(m.group(1)) or {}) if m else {}


def headings(text: str) -> set[str]:
    return {m.group(1).strip() for m in re.finditer(r"^#{2,3}\s+(.+)$", text,
                                                    re.M)}


def run(root: Path = ROOT) -> list[tuple[str, str, list[str]]]:
    std = yaml.safe_load((root / "standard.yaml").read_text())
    proj = project.load(root)
    results: list[tuple[str, str, list[str]]] = []

    def rule(rid: str, title: str, problems: list[str]) -> None:
        results.append((rid, title, problems))

    rule("CARS-K1", "project.yaml declares the standard version",
         [] if proj.get("standard") == std["standard"] else
         [f"project.yaml standard is {proj.get('standard')!r},"
          f" expected {std['standard']!r}"])

    rule("CARS-D1", "required files exist",
         [f"missing {f}" for f in std["required_files"]
          if not (root / f).exists()])

    agents = (root / "AGENTS.md").read_text() if (root / "AGENTS.md") \
        .exists() else ""
    have = headings(agents)
    rule("CARS-A1", "AGENTS.md has the required sections",
         [f"AGENTS.md has no '## {s}'" for s in std["agents_md_sections"]
          if s not in have])

    make = (root / "Makefile").read_text()
    targets = set(re.findall(r"^([a-z][a-z0-9 -]*):", make, re.M))
    targets = {t for line in targets for t in line.split()}
    rule("CARS-E1", "the standard make targets exist",
         [f"Makefile has no target {t}" for t in std["required_make_targets"]
          if t not in targets])
    rule("CARS-K2", "every project.yaml command is a make target",
         [f"commands.{k}: {v!r} is not a Makefile target"
          for k, v in proj["commands"].items()
          if v.split()[1] not in targets])

    skill_problems = []
    skills = {p.parent.name: p for p in (root / ".agents/skills")
              .glob("*/SKILL.md")}
    for name in std["required_skills"]:
        if name not in skills:
            skill_problems.append(f"no skill {name}")
    for name, path in skills.items():
        text = path.read_text()
        fm = front_matter(text)
        if fm.get("name") != name or not fm.get("description"):
            skill_problems.append(f"{path.relative_to(root)}: front matter"
                                  " needs name (= folder) and description")
        for s in std["skill_sections"]:
            if s not in headings(text):
                skill_problems.append(f"{path.relative_to(root)}: no"
                                      f" '## {s}'")
    rule("CARS-A2", "skills follow the Agent Skills format", skill_problems)

    role_problems = []
    roles = {p.name[:-len(".agent.md")]: p for p in
             (root / ".github/agents").glob("*.agent.md")}
    for name in std["required_roles"]:
        if name not in roles:
            role_problems.append(f"no .github/agents/{name}.agent.md")
    for name, path in roles.items():
        fm = front_matter(path.read_text())
        if not fm.get("description") or "tools" not in fm:
            role_problems.append(f"{path.relative_to(root)}: needs"
                                 " description and tools")
    rule("CARS-A3", "agent roles declare their tools", role_problems)

    sync = subprocess.run([sys.executable, str(root / "tools/sync_agents.py"),
                           "--check"], capture_output=True, text=True)
    rule("CARS-A4", "Claude Code copies of skills and roles are current",
         [] if sync.returncode == 0 else sync.stdout.strip().splitlines())

    spdx_problems = []
    lic = proj["project"]["license"]
    for d in std["spdx_paths"]:
        base = root / d
        for f in [base] if base.is_file() else sorted(base.rglob("*")):
            if f.suffix in std["spdx_suffixes"] and f.is_file():
                head = "\n".join(f.read_text(errors="replace")
                                 .splitlines()[:12])
                m = SPDX.search(head)
                if not m:
                    spdx_problems.append(f"{f.relative_to(root)}: no"
                                         " SPDX-License-Identifier in its"
                                         " first lines")
                elif m.group(1) != lic:
                    spdx_problems.append(f"{f.relative_to(root)}: SPDX"
                                         f" {m.group(1)}, project is {lic}")
    rule("CARS-L1", "source files carry an SPDX license identifier",
         spdx_problems)

    ci_text = "\n".join(p.read_text() for p in
                        (root / ".github/workflows").glob("*.yml"))
    rule("CARS-Q1", "CI runs the same gate as developers",
         [f"no workflow runs '{c}'" for c in std["ci_must_run"]
          if c not in ci_text])

    ruleset = root / ".github/rulesets/main.json"
    rs_problems = []
    if ruleset.exists():
        import json
        rs = json.loads(ruleset.read_text())
        kinds = {r["type"] for r in rs.get("rules", [])}
        for need in ("pull_request", "required_status_checks",
                     "non_fast_forward", "deletion"):
            if need not in kinds:
                rs_problems.append(f"ruleset has no {need} rule")
    rule("CARS-S1", "main is protected by a ruleset", rs_problems)
    return results


def main() -> int:
    results = run()
    failed = 0
    for rid, title, problems in results:
        print(f"  {'ok  ' if not problems else 'FAIL'}  {rid}  {title}")
        for p in problems:
            print(f"          {p}")
        failed += bool(problems)
    if failed:
        print(f"standard: {failed} rule(s) fail (STANDARD.md explains each)")
        return 1
    print(f"standard: ok ({len(results)} rules of"
          f" {yaml.safe_load((ROOT / 'standard.yaml').read_text())['standard']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
