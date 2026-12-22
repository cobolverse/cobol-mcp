# SPDX-License-Identifier: MIT
"""The COBOL compilers: how to call each, and what their messages mean."""

from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass, field

from . import corn, runner, toolbox
from .workspace import ToolError, Workspace

NAMES = ("gnucobol", "gcobol", "cobol2rust", "ferrobol")
STANDARDS = ("default", "ibm", "mf", "mvs", "acu", "rm", "bs2000",
             "cobol85", "cobol2002", "cobol2014")
MAX_DIAGNOSTICS = 50

INSTALL = {
    "gnucobol": "GnuCOBOL (cobc) is not installed. Run `cobol-mcp setup"
                " --system`, or install it: apt install gnucobol3, brew"
                " install gnucobol.",
    "gcobol": "gcobol is not installed. It is part of GCC 15 and later:"
              " apt install gcobol-16 on Ubuntu 26.04. $GCOBOL can name it.",
    "ferrobol": "ferrobol is not installed. Build it from"
                " https://github.com/cobolverse/ferrobol and put it on PATH,"
                " or name it in $FERROBOL.",
    "cobol2rust": "cobol2rust needs rustc and cargo: https://rustup.rs",
}


def command(name: str) -> str | None:
    """The executable behind a compiler, or None if it isn't here."""
    if name == "gnucobol":
        return shutil.which(corn.command_for("cobc"))
    if name == "gcobol":
        for c in (os.environ.get("GCOBOL"), "gcobol", "gcobol-16",
                  "gcobol-15"):
            if c and shutil.which(c):
                return shutil.which(c)
        return None
    if name == "ferrobol":
        return shutil.which(os.environ.get("FERROBOL") or "ferrobol")
    if name == "cobol2rust":
        return shutil.which("rustc") if corn.have("cargo") else None
    raise ToolError(f"no compiler {name!r}: {', '.join(NAMES)}")


def available() -> list[str]:
    return [n for n in NAMES if command(n)]


def need(name: str) -> str:
    found = command(name)
    if not found:
        have = ", ".join(available()) or "none"
        raise ToolError(f"{INSTALL[name]} Compilers here: {have}.")
    return found


@dataclass
class Build:
    ok: bool
    diagnostics: list[dict] = field(default_factory=list)
    output: str = ""              # what the compiler said, when not parsed
    run: list[str] = field(default_factory=list)
    seconds: float = 0.0
    dropped: int = 0              # diagnostics over the limit

    @property
    def errors(self) -> list[dict]:
        return [d for d in self.diagnostics if d["severity"] == "error"]


# file:12: error: text [-Wsomething]    file:12:8: error: text
LINE = re.compile(
    r"^(?P<file>[^\s:][^:]*):(?P<line>\d+):(?:(?P<col>\d+):)? ?"
    r"(?P<sev>fatal error|error|warning|note):? ?(?P<msg>.*?)"
    r"(?: \[(?:-W(?:error=)?)?(?P<code>[\w-]+)\])?$")
# cobol2rust: error: line 12: text      error: file:12: cobfront: text
# ferrobol:   parse error: line 12: text   codegen error: line 12: text
ERROR_FIRST = re.compile(
    r"^(?:(?:parse|codegen) )?error: (?:line |(?P<file>[^\s:]+):)(?P<line>\d+):"
    r"(?:(?P<col>\d+):)? (?:error: )?(?P<msg>.*)$")
FERROBOL_SUMMARY = re.compile(r"\Acompiled \S+ \(\d+ data items, .*\)\n")
NOISE = ("_FORTIFY_SOURCE", "location of the previous definition",
         "<command-line>")


def parse(text: str, ws: Workspace) -> tuple[list[dict], list[str]]:
    """(diagnostics, the lines that weren't one)"""
    found, rest = [], []
    for line in ws.relabel(text).splitlines():
        if any(n in line for n in NOISE) or not line.strip():
            continue
        m = LINE.match(line) or ERROR_FIRST.match(line)
        if not m:
            rest.append(line)
            continue
        g = m.groupdict()
        d = {"severity": (g.get("sev") or "error").replace("fatal ", ""),
             "line": int(g["line"]),
             "message": g["msg"].removeprefix("cobfront: ")}
        if g.get("col"):
            d["column"] = int(g["col"])
        if g.get("code"):
            d["code"] = g["code"]
        if g.get("file") and g["file"] != ws.label:
            d["file"] = g["file"]
        else:
            source = ws.line(d["line"])
            if source:
                d["source"] = source
        if d not in found:
            found.append(d)
    return found, rest


def build(ws: Workspace, name: str, *, standard: str = "default",
          checks: bool = True, warnings: bool = True, link: bool = True,
          quick: bool = False, timeout: float = 120,
          ctx: runner.Context | None = None) -> Build:
    """Compile. link=False only checks the program, where that's quicker;
    quick=True makes a slower program sooner."""
    ctx = ctx or runner.Context()
    exe = ws.dir / f"built_{name}"
    sources = [str(ws.main), *map(str, ws.modules)]
    compiler = need(name)
    if standard != "default" and name != "gnucobol":
        raise ToolError(f"`standard` is a GnuCOBOL setting; {name} has none")
    steps, run = [], [str(exe)]
    if name == "gnucobol":
        steps.append([
            compiler, "-x", "-free" if ws.free else "-fixed",
            *([f"-std={standard}"] if standard != "default" else []),
            *(["-debug"] if checks else []), *(["-Wall"] if warnings else []),
            *([] if link else ["-fsyntax-only"]),
            *ws.include_flags, *(["-o", str(exe)] if link else []), *sources])
    elif name == "gcobol":
        steps.append([
            compiler, "-ffree-form" if ws.free else "-ffixed-form",
            *([] if link else ["-fsyntax-only"]),
            *ws.include_flags, *(["-o", str(exe)] if link else []), *sources])
    elif name == "cobol2rust":
        rs = str(exe) + ".rs"
        steps.append([sys.executable, str(toolbox.ensure("cobol2rust")),
                      *sources, "-o", rs, *ws.include_flags])
        if link:
            steps.append([compiler, "--edition", "2021",
                          "-C", f"opt-level={0 if quick else 1}",
                          "-A", "warnings", "--crate-name", exe.name,
                          rs, "-o", str(exe)])
    else:  # ferrobol compiles into memory, again each time it runs
        if ws.modules:
            raise ToolError("ferrobol takes one program, without `modules`")
        ws.gather_copybooks("copybooks")  # the one place it looks
        steps.append([compiler, str(ws.main), "--no-run"])
        run = [compiler, str(ws.main)]

    result = Build(True, run=run)
    for i, step in enumerate(steps):
        ctx.progress(f"Compiling with {name}")
        r = runner.run(step, cwd=ws.dir, env=toolbox.env(), timeout=timeout,
                       ctx=ctx)
        result.seconds += r.seconds
        if r.timed_out:
            raise ToolError(f"{name} did not finish compiling in"
                            f" {timeout:g} seconds")
        found, rest = parse(r.stderr + r.stdout, ws)
        if i and r.returncode:
            # rustc turned down cobol2rust's Rust: not the program's fault.
            result.output = ("cobol2rust translated the program, but rustc"
                             " rejected the result. That is a cobol2rust"
                             " bug.\n" + "\n".join(rest[:30]))
            return _failed(result)
        result.diagnostics += found
        if r.returncode:
            if not result.errors:
                result.output = "\n".join(rest[:60])
            return _failed(result)
    _limit(result)
    return result


def _failed(b: Build) -> Build:
    b.ok = False
    _limit(b)
    return b


def _limit(b: Build) -> None:
    order = {"error": 0, "warning": 1, "note": 2}
    b.diagnostics.sort(key=lambda d: order[d["severity"]])
    b.dropped = max(0, len(b.diagnostics) - MAX_DIAGNOSTICS)
    del b.diagnostics[MAX_DIAGNOSTICS:]
    b.seconds = round(b.seconds, 2)


def execute(ws: Workspace, b: Build, *, stdin: str = "",
            args: list[str] | None = None, timeout: float = 10,
            ctx: runner.Context | None = None, cwd=None) -> runner.Result:
    """Run what build() made, in its own directory, with a bare environment."""
    where = cwd or ws.dir / "run"
    where.mkdir(exist_ok=True)
    r = runner.run([*b.run, *(args or [])], cwd=where,
                   env=runner.program_env(str(where)), stdin=stdin,
                   timeout=timeout, ctx=ctx)
    r.stderr = FERROBOL_SUMMARY.sub("", r.stderr)
    return r
