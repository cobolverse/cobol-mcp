# SPDX-License-Identifier: MIT
"""Load and validate project.yaml, the repository's machine-readable facts."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load(root: Path = ROOT, validate: bool = True) -> dict:
    data = yaml.safe_load((root / "project.yaml").read_text(encoding="utf-8"))
    if validate:
        errors = schema_errors(data, root)
        if errors:
            for e in errors:
                print(f"project.yaml: {e}", file=sys.stderr)
            sys.exit("project.yaml does not match schemas/project.schema.json;"
                     " fix it before anything else.")
    return data


def schema_errors(data: dict, root: Path = ROOT) -> list[str]:
    import jsonschema

    schema = json.loads((root / "schemas/project.schema.json").read_text())
    validator = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.absolute_path)) or '(top)'}: {e.message}"
            for e in sorted(validator.iter_errors(data), key=str)]


def main() -> int:
    data = load(validate=False)
    errors = schema_errors(data)
    for e in errors:
        print(f"project.yaml: {e}")
    names = [c["name"] for c in data["architecture"]["components"]]
    for c in data["architecture"]["components"]:
        if not (ROOT / c["path"]).exists():
            errors.append(f"component {c['name']}: path {c['path']} missing")
            print(f"project.yaml: component {c['name']}: no {c['path']}")
        for d in c["depends_on"]:
            if d not in names:
                errors.append(d)
                print(f"project.yaml: {c['name']} depends on unknown {d}")
    for key in ("interfaces", "generated"):
        for item in data.get(key, []):
            for field in ("spec", "record"):
                if field in item and not (ROOT / item[field]).exists():
                    errors.append(item[field])
                    print(f"project.yaml: {key} {item.get('name', '')}:"
                          f" {item[field]} does not exist")
    for p in data["protected_paths"]:
        if not (ROOT / p["path"]).exists():
            errors.append(p["path"])
            print(f"project.yaml: protected path {p['path']} does not exist")
    if errors:
        return 1
    print(f"project.yaml: ok ({len(names)} components)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
