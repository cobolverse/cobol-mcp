# SPDX-License-Identifier: MIT
"""The program a tool call is about, copied into a scratch directory.

Tools never work in the person's project: they read from it (only inside the
allowed roots) and write to a directory that is deleted afterwards.
"""

from __future__ import annotations

import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import corn

COPY_DIRS = ("copy", "copylib", "copybooks", "cpy")


class ToolError(Exception):
    """Something the model can act on. Becomes a tool result with isError."""


@dataclass
class Workspace:
    dir: Path                     # scratch, deleted afterwards
    main: Path                    # the program, in dir
    label: str                    # what to call it: the path given, or a name
    free: bool
    modules: list[Path] = field(default_factory=list)
    includes: list[Path] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return read_text(self.main)

    @property
    def include_flags(self) -> list[str]:
        return [a for d in self.includes for a in ("-I", str(d))]

    def gather_copybooks(self, name: str) -> None:
        """All the copybooks in one directory beside the program."""
        where = self.dir / name
        if where.exists():
            return
        where.mkdir()
        for d in self.includes:
            for f in d.iterdir():
                link = where / f.name
                if f.is_file() and not link.is_symlink():
                    link.symlink_to(f)

    def relabel(self, text: str) -> str:
        """Scratch paths back into the names the caller knows."""
        for real, shown in sorted(self.labels.items(), key=lambda kv:
                                  -len(kv[0])):
            text = text.replace(real, shown)
        return text.replace(str(self.dir) + "/", "")

    def line(self, n: int) -> str:
        lines = self.text.splitlines()
        return lines[n - 1].strip() if 0 < n <= len(lines) else ""


class Opener:
    """Opens workspaces, and decides which paths may be read."""

    def __init__(self, roots: list[Path]):
        self.roots = [r.resolve() for r in roots]

    def allowed(self, name: str) -> Path:
        given = Path(name).expanduser()
        options = [given] if given.is_absolute() else \
            [r / given for r in self.roots]
        for p in options:
            p = p.resolve()  # follows symlinks, so one can't lead outside
            if any(p.is_relative_to(r) for r in self.roots):
                if p.is_file():
                    return p
            elif given.is_absolute():
                raise ToolError(
                    f"{name} is outside the directories this server may read"
                    f" ({', '.join(map(str, self.roots))}). Pass the program"
                    " as `source`, or start the server with --root.")
        raise ToolError(f"no such file: {name} (looked in"
                        f" {', '.join(map(str, self.roots))})")

    def open(self, args: dict) -> "Workspace":
        source, path = args.get("source"), args.get("path")
        if (source is None) == (path is None):
            raise ToolError("give either `source` (the program's text) or"
                            " `path` (a file), not both and not neither")
        scratch = Path(tempfile.mkdtemp(prefix="cobol-mcp-")).resolve()
        try:
            return self._fill(scratch, source, path, args)
        except BaseException:
            shutil.rmtree(scratch, ignore_errors=True)
            raise

    def _fill(self, scratch: Path, source, path, args) -> Workspace:
        includes, labels = [], {}
        copybooks = args.get("copybooks") or {}
        if copybooks:
            (scratch / "copy").mkdir()
            includes.append(scratch / "copy")
            for name, text in copybooks.items():
                if "." not in name:
                    name += ".cpy"
                write_text(scratch / "copy" / safe_name(name), text)
        if path is not None:
            real = self.allowed(path)
            source, label = read_text(real), path
            main = scratch / (safe_stem(real.stem) + ".cbl")
            includes += self._includes_near(real)
        else:
            label = "program.cbl"
            main = scratch / label
        if not source.strip():
            raise ToolError("the program is empty")
        write_text(main, source)
        labels[str(main)] = label
        free = {"free": True, "fixed": False}.get(
            args.get("format") or "auto")
        if free is None:
            free = corn.is_free(source)

        modules = []
        for i, m in enumerate(args.get("modules") or []):
            if ("source" in m) == ("path" in m):
                raise ToolError("each of `modules` needs either `source` or"
                                " `path`")
            if "path" in m:
                real = self.allowed(m["path"])
                text, shown = read_text(real), m["path"]
                includes += [d for d in self._includes_near(real)
                             if d not in includes]
            else:
                text, shown = m["source"], f"module{i + 1}.cbl"
            f = scratch / f"module{i + 1}.cbl"
            write_text(f, text)
            labels[str(f)] = shown
            modules.append(f)
        return Workspace(scratch, main, label, free, modules, includes,
                         labels)

    def _includes_near(self, program: Path) -> list[Path]:
        """Copybook directories: beside the program, and what cobpkg has
        already fetched for its package. Nothing is downloaded here."""
        dirs = [program.parent]
        for base in (program.parent, *program.parent.parents):
            if not any(base.is_relative_to(r) for r in self.roots):
                break
            dirs += [base / d for d in COPY_DIRS]
            if (base / corn.MANIFEST).is_file():
                dirs.append(base / ".cobpkg" / "include")
                break
        return [d for d in dirs if d.is_dir()]


def close(ws: Workspace) -> None:
    shutil.rmtree(ws.dir, ignore_errors=True)


def safe_name(name: str) -> str:
    """A plain file name. Names come from the caller, and become paths."""
    if PurePosixPath(name).name != name or "\\" in name or "\0" in name \
            or name in ("", ".", ".."):
        raise ToolError(f"{name!r} is not a plain file name")
    return name


def safe_stem(stem: str) -> str:
    """cobc is picky about file names it derives module names from."""
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", stem)
    return stem if stem[:1].isalpha() else "p" + stem


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="surrogateescape")


def write_text(path: Path, text: str) -> None:
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8", errors="surrogateescape",
                    newline="\n")
