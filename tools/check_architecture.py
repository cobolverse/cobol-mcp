#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the code against the architecture declared in project.yaml.

Reads the imports of every Python file in a component, works out which
component each one belongs to, and fails on:
  - an import of another component that depends_on doesn't declare
  - a constraint broken (no_dependency, no_cycles, stdlib_only)
  - a Python file at the root, or in site/ or tests/, in no component
  - docs/architecture.mmd out of date (make docs regenerates it)

  tools/check_architecture.py                 check
  tools/check_architecture.py --json FILE     also write the actual graph
  tools/check_architecture.py --write-docs    regenerate docs/architecture.mmd
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project  # noqa: E402

MERMAID = "docs/architecture.mmd"
UNOWNED = {"tools", "evals", ".claude", "build"}


def imports(path: Path) -> list[tuple[int, str]]:
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out += [(node.lineno, a.name.split(".")[0]) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            out.append((node.lineno, (node.module or "").split(".")[0]))
    return out


def files_of(root: Path, component: dict) -> list[Path]:
    base = root / component["path"]
    return [base] if base.is_file() else sorted(base.rglob("*.py"))


def check(root: Path, data: dict) -> tuple[list[str], dict]:
    comps = data["architecture"]["components"]
    errors: list[str] = []
    owner = {f: c["name"] for c in comps for f in files_of(root, c)}
    modules = {(f.parent.name if f.name == "__init__.py" else f.stem): c
               for f, c in owner.items()}
    for f in sorted(root.rglob("*.py")):
        rel = f.relative_to(root)
        if f not in owner and rel.parts[0] not in UNOWNED:
            errors.append(f"{rel}: belongs to no component. Add it to"
                          " architecture.components in project.yaml, or move"
                          " it into one.")

    edges: dict[tuple[str, str], list[str]] = {}
    foreign: list[tuple[str, str, str]] = []
    for f, comp in owner.items():
        for line, name in imports(f):
            where = f"{f.relative_to(root).as_posix()}:{line}"
            if name in modules:
                edges.setdefault((comp, modules[name]), []).append(
                    f"{where} import {name}")
            elif name not in sys.stdlib_module_names:
                foreign.append((comp, where, name))

    declared = {c["name"]: set(c["depends_on"]) for c in comps}
    for (a, b), where in sorted(edges.items()):
        if a != b and b not in declared[a]:
            errors.append(f"{where[0]}: {a} depends on {b}, which project.yaml"
                          f" does not allow (architecture.components[{a}]"
                          f".depends_on). Remove the dependency, or propose"
                          f" the change in specs/proposed/ first.")

    actual = {a: {b for (x, b) in edges if x == a and b != a}
              for a in declared}
    for rule in data["architecture"]["constraints"]:
        kind, why = rule["rule"], rule.get("reason", "")
        if kind == "no_dependency":
            for (a, b), where in sorted(edges.items()):
                if a == rule["from"] and a != b and rule["to"] in ("*", b):
                    errors.append(f"{where[0]}: breaks the constraint '{a}"
                                  f" cannot depend on {rule['to']}': {why}")
            for b in declared.get(rule["from"], ()):
                if rule["to"] in ("*", b):
                    errors.append(f"project.yaml: {rule['from']}.depends_on"
                                  f" lists {b}, which a no_dependency"
                                  f" constraint forbids.")
        elif kind == "no_cycles":
            for graph, label in ((declared, "declared"), (actual, "actual")):
                cycle = find_cycle(graph)
                if cycle:
                    errors.append(f"{label} dependencies have a cycle: "
                                  + " -> ".join(cycle))
        elif kind == "stdlib_only":
            errors += [f"{where}: {name} is not in the standard library: {why}"
                       for comp, where, name in foreign if comp in rule["in"]]

    graph = {
        "components": {c["name"]: {"path": c["path"], "kind": c["kind"],
                                   "declared": sorted(c["depends_on"]),
                                   "actual": sorted(actual[c["name"]])}
                       for c in comps},
        "edges": [{"from": a, "to": b, "evidence": w}
                  for (a, b), w in sorted(edges.items()) if a != b],
        "files": {f.relative_to(root).as_posix(): c
                  for f, c in owner.items()},
    }
    return errors, graph


def find_cycle(graph: dict[str, set[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        state[n] = 1
        stack.append(n)
        for m in sorted(graph.get(n, ())):
            if state.get(m) == 1:
                return stack[stack.index(m):] + [m]
            if m not in state:
                found = visit(m)
                if found:
                    return found
        stack.pop()
        state[n] = 2
        return None

    for n in sorted(graph):
        if n not in state:
            found = visit(n)
            if found:
                return found
    return None


def mermaid(data: dict) -> str:
    lines = ["%% Generated by tools/check_architecture.py --write-docs from",
             "%% project.yaml. Do not edit: run make docs.",
             "graph TD"]
    for c in data["architecture"]["components"]:
        lines.append(f'    {c["name"]}["{c["name"]}<br/><small>{c["path"]}'
                     f'</small>"]')
    for c in data["architecture"]["components"]:
        for d in c["depends_on"]:
            lines.append(f"    {c['name']} --> {d}")
    for r in data["architecture"]["constraints"]:
        if r["rule"] == "no_dependency" and r["to"] != "*":
            lines.append(f"    {r['from']} -. forbidden .-x {r['to']}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=project.ROOT)
    ap.add_argument("--json", type=Path, help="write the actual graph here")
    ap.add_argument("--write-docs", action="store_true")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    data = project.load(root)

    if args.write_docs:
        (root / MERMAID).write_text(mermaid(data))
        print(f"wrote {MERMAID}")
        return 0

    errors, graph = check(root, data)
    doc = root / MERMAID
    if not doc.exists() or doc.read_text() != mermaid(data):
        errors.append(f"{MERMAID} is out of date with project.yaml: run"
                      " make docs (never edit it by hand).")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(graph, indent=2) + "\n")
    for e in errors:
        print(f"architecture: {e}")
    if errors:
        print(f"architecture: {len(errors)} problem(s)")
        return 1
    n = len(graph["edges"])
    print(f"architecture: ok ({len(graph['files'])} files,"
          f" {len(graph['components'])} components, {n} cross-component"
          f" dependencies, all declared)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
