#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The house style, checked with the standard library only.

  tools/house_style.py            lint: every problem as path:line: RULE text
  tools/house_style.py --format   rewrite what's mechanical (ST001, ST002)
  tools/house_style.py --check    fail if --format would change anything

  ST001 no trailing spaces, tabs (outside Makefiles) or CRLF
  ST002 one newline at the end of the file
  ST003 Python lines up to 99 columns, COBOL up to 72
  ST004 Python compiles, and every import is used
  ST005 no bare `except:`
  ST006 no shell=True: names of files and programs go into commands
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUFFIXES = {".py", ".sh", ".cbl", ".cob", ".cpy", ".cut", ".html", ".css",
            ".js", ".toml", ".yml", ".yaml"}
WIDTH = {".py": 99, ".cbl": 72, ".cob": 72, ".cpy": 72, ".cut": 72}


def formatted(text: str) -> str:
    lines = [line.expandtabs(4).rstrip()
             for line in text.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).rstrip("\n") + "\n" if text.strip() else ""


def lint_python(text: str) -> list[tuple[int, str, str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        return [(e.lineno or 1, "ST004", f"does not compile: {e.msg}")]
    out = []
    lines = text.splitlines()
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if getattr(node, "module", "") == "__future__":
                continue
            for a in node.names:
                name = (a.asname or a.name).split(".")[0]
                if name not in names:
                    out.append((node.lineno, "ST004", f"{name} imported but"
                                " never used"))
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            out.append((node.lineno, "ST005", "bare except; name what you"
                        " expect"))
        elif isinstance(node, ast.keyword) and node.arg == "shell" \
                and not (isinstance(node.value, ast.Constant)
                         and node.value.value is False) \
                and "# trusted:" not in lines[node.value.lineno - 1]:
            out.append((node.value.lineno, "ST006", "shell=True; pass a"
                        " list (or say why with `# trusted: reason`)"))
    return out


def lint(path: Path, text: str) -> list[tuple[int, str, str]]:
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        if line != line.rstrip() or "\t" in line:
            out.append((n, "ST001", "trailing space, tab or CR; run make"
                        " format"))
        width = WIDTH.get(path.suffix)
        if width and len(line) > width:
            out.append((n, "ST003", f"{len(line)} columns, over {width}"))
    if text and (not text.endswith("\n") or text.endswith("\n\n")):
        out.append((text.count("\n") + 1, "ST002", "end the file with one"
                    " newline"))
    if path.suffix == ".py":
        out += lint_python(text)
    return sorted(out)


def sources() -> list[Path]:
    names = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
        capture_output=True, text=True, check=True).stdout.splitlines()
    return [ROOT / n for n in names if Path(n).suffix in SUFFIXES
            and not n.startswith("evals/") and (ROOT / n).is_file()]


def main(argv: list[str] | None = None) -> int:
    mode = (sys.argv[1:] if argv is None else argv) or [""]
    bad = 0
    files = sources()
    for path in files:
        text = path.read_bytes().decode("utf-8")
        rel = path.relative_to(ROOT)
        if mode[0] in ("--format", "--check"):
            want = formatted(text)
            if want != text:
                bad += 1
                word = "would change" if mode[0] == "--check" else "formatted"
                print(f"{rel}: {word}")
                if mode[0] == "--format":
                    path.write_text(want, encoding="utf-8", newline="")
        else:
            for line, rule, message in lint(path, text):
                bad += 1
                print(f"{rel}:{line}: {rule} {message}")
    if mode[0] == "--format":
        return 0
    if bad:
        print(f"style: {bad} problem(s)")
        return 1
    print(f"style: ok ({len(files)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
