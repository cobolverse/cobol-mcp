# SPDX-License-Identifier: MIT
"""The tools: what the model sees, and what each one does."""

from __future__ import annotations

import difflib
import json
import os
import re
import shlex
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__, compilers, corn, explain, runner, toolbox
from . import reduce as reducing
from . import workspace
from .workspace import Opener, ToolError, Workspace

# --------------------------------------------------------------------------
# What the model sees
# --------------------------------------------------------------------------

PROGRAM = {
    "source": {"type": "string", "description":
               "The COBOL program's text. Give this or `path`."},
    "path": {"type": "string", "description":
             "A COBOL file on the server's computer, absolute or relative to"
             " a directory the server may read. It is never changed."
             " Copybooks beside it, or in copy/, copybooks/, copylib/ or"
             " cpy/, are found by themselves."},
    "copybooks": {"type": "object", "description":
                  "Copybooks the program COPYs, as name to text, e.g."
                  " {\"CUSTREC.cpy\": \"01 CUST-REC. ...\"}.",
                  "additionalProperties": {"type": "string"}},
    "format": {"type": "string", "enum": ["auto", "fixed", "free"],
               "description": "Source format. auto (default) goes by where"
               " IDENTIFICATION DIVISION starts, or a >>SOURCE directive."},
}
MODULES = {"modules": {"type": "array", "description":
                       "Other programs it CALLs, linked in.", "items": {
                           "type": "object", "properties": {
                               "source": {"type": "string"},
                               "path": {"type": "string"}},
                           "additionalProperties": False}}}
RUNNING = {
    "stdin": {"type": "string", "description": "What ACCEPT reads."},
    "args": {"type": "array", "items": {"type": "string"},
             "description": "Command-line arguments."},
    "timeout_seconds": {"type": "number", "minimum": 1, "maximum": 300,
                        "description": "Stop the program after this long"
                        " (default 10)."},
}
COMPILER = {"type": "string", "enum": list(compilers.NAMES)}


def schema(properties: dict, required=()) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(required), "additionalProperties": False}


@dataclass
class Tool:
    name: str
    title: str
    description: str
    properties: dict
    handler: Callable
    required: tuple = ()
    runs_code: bool = False

    def listing(self) -> dict:
        return {
            "name": self.name, "title": self.title,
            "description": self.description,
            "inputSchema": schema(self.properties, self.required),
            # A COBOL program can do anything its user can (CALL "SYSTEM"),
            # so the tools that run one say so, and clients can ask first.
            "annotations": {"title": self.title,
                            "readOnlyHint": not self.runs_code,
                            "destructiveHint": self.runs_code,
                            "idempotentHint": not self.runs_code,
                            "openWorldHint": self.runs_code}}


INSTRUCTIONS = """\
Tools for working on COBOL with real compilers instead of from memory. Every \
tool takes the program as `source` or `path`, works on a copy, and never \
changes the person's files: write changes back yourself.

- After writing or changing COBOL, compile_cobol, then run_cobol or \
test_cobol. Don't report that a program works without having run it.
- Before explaining or changing a program you didn't write, explain_cobol: it \
gives the real control flow, who changes each field and the byte layout.
- A wrong value at run time: trace_cobol_field says which statement set it.
- Two compilers disagree, or one misbehaves: compare_cobol_compilers, then \
reduce_cobol for a program small enough to put in a bug report.
- Something is not installed: cobol_toolchain."""


# --------------------------------------------------------------------------
# What each one does
# --------------------------------------------------------------------------

def diagnostics(b: compilers.Build) -> dict:
    out: dict = {}
    if b.diagnostics:
        out["diagnostics"] = b.diagnostics
    if b.dropped:
        out["more_diagnostics"] = b.dropped
    if b.output:
        out["output"] = b.output
    return out


def clip(text: str, head: int = 16_000, tail: int = 4_000) -> str:
    """Long output costs the model more than it tells: keep both ends."""
    if len(text) <= head + tail:
        return text
    return (text[:head] + f"\n[... {len(text) - head - tail:,} characters"
            " left out ...]\n" + text[-tail:])


def outcome(r: runner.Result, ws: Workspace, timeout: float) -> dict:
    out: dict = {"stdout": clip(r.stdout)}
    if r.stderr:
        out["stderr"] = clip(ws.relabel(r.stderr))
    out["exit_code"] = r.returncode
    out["seconds"] = r.seconds
    if r.signal:
        out["killed_by"] = r.signal
    if r.timed_out:
        out["stopped"] = f"still running after {timeout:g} seconds"
    if r.truncated:
        out["stopped"] = (f"wrote more than {runner.OUTPUT_LIMIT:,} bytes of"
                          " output; an endless loop?")
    return out


def compile_cobol(ws: Workspace, a: dict, ctx) -> dict:
    name = a.get("compiler", "gnucobol")
    b = compilers.build(ws, name, standard=a.get("standard", "default"),
                        link=name == "cobol2rust", ctx=ctx)
    return {"compiles": b.ok, "compiler": name, **diagnostics(b)}


def run_cobol(ws: Workspace, a: dict, ctx) -> dict:
    name = a.get("compiler", "gnucobol")
    b = compilers.build(ws, name, standard=a.get("standard", "default"),
                        ctx=ctx)
    if not b.ok:
        return {"compiles": False, "compiler": name, **diagnostics(b)}
    where = ws.dir / "run"
    where.mkdir()
    for file, text in (a.get("files") or {}).items():
        workspace.write_text(where / workspace.safe_name(file), text)
    timeout = a.get("timeout_seconds", 10)
    ctx.progress("Running")
    r = compilers.execute(ws, b, stdin=a.get("stdin", ""), args=a.get("args"),
                          timeout=timeout, ctx=ctx)
    out = {"compiles": True, "compiler": name, **outcome(r, ws, timeout)}
    written = files_after(where, a.get("files") or {})
    if written:
        out["files"] = written
    warnings = [d for d in b.diagnostics if d["severity"] == "warning"]
    if warnings:
        out["warnings"] = warnings[:10]
    return out


def files_after(where: Path, before: dict) -> dict:
    """The files the program made or changed, if they are small enough."""
    out: dict = {}
    for f in sorted(where.rglob("*"))[:20]:
        if f.is_symlink() or not f.is_file():
            continue
        name = f.relative_to(where).as_posix()
        size = f.stat().st_size
        if size > 50_000:
            out[name] = f"({size:,} bytes, too large to show)"
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if text.rstrip("\n") != (before.get(name) or "\0").rstrip("\n"):
            out[name] = text
    return out


def compare(ws: Workspace, a: dict, ctx) -> dict:
    names = a.get("compilers") or compilers.available()
    if len(set(names)) < 2:
        raise ToolError("comparing takes two compilers, and here there is"
                        f" only: {', '.join(names) or 'none'}. See"
                        " cobol_toolchain.")
    timeout = a.get("timeout_seconds", 10)
    results, said = [], {}
    for name in dict.fromkeys(names):
        b = compilers.build(ws, name, warnings=False, ctx=ctx)
        entry = {"compiler": name, "compiles": b.ok, **diagnostics(b)}
        if b.ok:
            ctx.progress(f"Running the {name} build")
            r = compilers.execute(ws, b, stdin=a.get("stdin", ""),
                                  args=a.get("args"), timeout=timeout,
                                  ctx=ctx, cwd=ws.dir / f"run-{name}")
            entry.update(outcome(r, ws, timeout))
            said[name] = (r.stdout, r.returncode)
        results.append(entry)
    out: dict = {"agree": len(set(said.values())) == 1 if len(said) > 1
                 else None}
    rejected = [r["compiler"] for r in results if not r["compiles"]]
    if rejected:
        out["rejected_by"] = rejected
    out["results"] = results
    first = next(iter(said), None)
    for name, (text, rc) in said.items():
        if (text, rc) != said[first]:
            out["first_difference"] = difference(first, said[first][0],
                                                 name, text) \
                or f"{first} exits {said[first][1]}, {name} exits {rc}"
            break
    return out


def difference(a: str, x: str, b: str, y: str) -> dict | None:
    p, q = x.splitlines(), y.splitlines()
    for i in range(max(len(p), len(q))):
        u = p[i] if i < len(p) else None
        v = q[i] if i < len(q) else None
        if u != v:
            return {"output_line": i + 1, a: u, b: v}
    return None


def test_cobol(ws: Workspace, a: dict, ctx, opener: Opener) -> dict:
    if ("suite" in a) == ("suite_path" in a):
        raise ToolError("give either `suite` (the tests' text) or"
                        " `suite_path` (a .cut file)")
    name = a.get("compiler", "gnucobol")
    found = compilers.need(name)
    text = a["suite"] if "suite" in a else \
        workspace.read_text(opener.allowed(a["suite_path"]))
    suite = ws.dir / "suite.cut"
    workspace.write_text(suite, text)
    flags = [str(suite), "--program", str(ws.main), *ws.include_flags,
             "--format", "free" if ws.free else "fixed"]
    seconds = a.get("timeout_seconds", 10)
    ctx.progress("Running the tests")
    junit = ws.dir / "junit.xml"
    if name == "cobol2rust":
        flags += ["--cobol2rust", str(toolbox.ensure("cobol2rust"))]
    elif name == "ferrobol":
        flags += ["--ferrobol", found]
    checks = ["--cobc-flags=-debug"] if name == "gnucobol" else []
    r = toolbox.run("cutlass", [*flags, *checks, "-c", name, "--junit",
                                str(junit), *patience(name, seconds)],
                    timeout=290, ctx=ctx,
                    cwd=ws.dir, extra={"GCOBOL": found}
                    if name == "gcobol" else None)
    if not junit.is_file():
        raise ToolError("the suite could not be run: "
                        + tidy(ws, r.stderr or r.stdout))
    out = read_junit(junit, ws)
    if a.get("coverage"):
        out["coverage"] = coverage(
            ws, [*flags, *patience("cobol2rust", seconds)], ctx)
    return out


def patience(compiler: str, seconds: float) -> list[str]:
    """cutlass has one limit, for compiling and for running. A compiler can
    take a while the first time a computer starts it, rustc above all."""
    return ["--timeout",
            str(seconds + (80 if compiler == "cobol2rust" else 20))]


def tidy(ws: Workspace, text: str) -> str:
    return ws.relabel(text).replace(str(ws.dir), "").strip()[-3000:]


def read_junit(path: Path, ws: Workspace) -> dict:
    cases = []
    for c in ET.parse(path).getroot().iter("testcase"):
        case = {"name": c.get("name"), "result": "passed",
                "suite_line": int(c.get("line") or 0)}
        for kind, word in (("failure", "failed"), ("error", "error")):
            problems = c.findall(kind)
            if problems:
                case["result"] = word
                case["details"] = [tidy(ws, p.text or p.get("message") or "")
                                   for p in problems]
        shown = c.findtext("system-out")
        if shown:
            case["displayed"] = shown.strip()[-2000:]
        cases.append(case)
    passed = sum(c["result"] == "passed" for c in cases)
    return {"passed": passed, "failed": len(cases) - passed, "tests": cases}


def coverage(ws: Workspace, flags: list[str], ctx) -> dict:
    """cobcov runs the suite again, on an instrumented cobol2rust build."""
    if ws.free:
        return {"unavailable": "cobcov needs fixed-format source"}
    toolbox.ensure("cobcov")
    ctx.progress("Measuring coverage")
    data = ["--data", str(ws.dir / "coverage")]
    ran = toolbox.run("cobcov", ["cutlass", *flags, *data], timeout=290,
                      ctx=ctx, cwd=ws.dir)
    r = toolbox.run("cobcov", ["report", *data, "-f", "json"], timeout=60,
                    ctx=ctx, cwd=ws.dir)
    try:
        report = json.loads(r.stdout)
    except json.JSONDecodeError:
        said = ran.stdout + ran.stderr
        if ran.timed_out or "timed out" in said:
            return {"unavailable": "it took too long; try again"}
        why = re.findall(r"^\s*error: .*$", said, re.M)
        return {"unavailable": "cobol2rust, which measures coverage, cannot"
                " compile this program: "
                + (why[0].strip() if why else tidy(ws, ran.stdout)[-300:])}
    s = report["summary"]
    out = {k: f"{s[k + '_hit']} of {s[k]}"
           for k in ("lines", "branches", "paragraphs")}
    for f in report["files"]:
        if Path(f["path"]).name != ws.main.name:
            continue
        missed = [int(n) for n, hits in f["lines"].items() if not sum(hits)]
        if missed:
            out["lines_not_run"] = sorted(missed)
        half = [{"line": int(n), "never": [
            label for label, h in zip(b["labels"], b["hits"]) if not h]}
            for n, bs in f["branches"].items() for b in bs
            if any(b["hits"]) and not all(b["hits"])]
        if half:
            out["branches_not_taken"] = half
    return out


def lint_cobol(ws: Workspace, a: dict, ctx) -> dict:
    if not corn.have("cobc"):
        compilers.need("gnucobol")
    for name in ("cobredef", "cobprune"):
        toolbox.ensure(name)
    project = corn.Project(
        ws.dir, {"package": {"format": "free" if ws.free else "fixed"}},
        package=True, _includes=ws.includes)
    ctx.progress("Checking")
    findings, skips = corn.lint([ws.main], project, set())
    out = []
    for f in findings:
        d = {"severity": f.severity, "line": f.line, "message": f.message,
             "check": f"{f.tool}/{f.code}"}
        name = ws.relabel(str(Path(f.file).resolve()))
        if name != ws.label:
            d["file"] = name
        elif ws.line(f.line):
            d["source"] = ws.line(f.line)
        out.append(d)
    counts = {s: sum(f["severity"] == s for f in out)
              for s in corn.SEVERITIES}
    result: dict = {"counts": counts, "findings": out[:100]}
    if skips:
        result["not_checked"] = [
            {"check": s.tool, "why": tidy(ws, s.why)} for s in skips]
    return result


def syntax_tree(ws: Workspace, ctx) -> dict:
    r = runner.run([toolbox.cobfront(), "parse", "--compact",
                    "--free" if ws.free else "--fixed", *ws.include_flags,
                    str(ws.main)], timeout=60, ctx=ctx, env=toolbox.env(),
                   limit=100_000_000)
    try:
        tree = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise ToolError("cobfront could not parse the program: "
                        + tidy(ws, r.stderr)) from None
    if not tree["programs"]:
        raise ToolError("no program found: " + tidy(
            ws, r.stderr or json.dumps(tree["diagnostics"][:5])))
    return tree


def layout(ws: Workspace, ctx) -> list[dict]:
    r = toolbox.run("cobls", ["layout", *ws.include_flags, "--tsv",
                              str(ws.main)], timeout=60, ctx=ctx)
    out = []
    for row in r.stdout.splitlines():
        cols = row.split("\t")
        if len(cols) < 10:
            continue
        name, *within = cols[3].split(" OF ")
        item = {"program": cols[0], "section": cols[1],
                "level": int(cols[2]), "name": name, "within": within,
                "offset": int(cols[4]), "bytes": int(cols[5])}
        if int(cols[6]) > 1:
            item["occurs"] = int(cols[6])
        if cols[7] == "1":
            item["unknown"] = True
        out.append(item)
    return out


def explain_cobol(ws: Workspace, a: dict, ctx) -> dict:
    ctx.progress("Reading the program")
    tree = syntax_tree(ws, ctx)
    last = len(ws.text.splitlines())
    programs = []

    def collect(nodes):
        for i, node in enumerate(nodes):
            end = nodes[i + 1]["pos"]["line"] - 1 if i + 1 < len(nodes) \
                else last
            programs.append(explain.Program(node, end))
            collect(node["nested"])
    collect(tree["programs"])
    fields = layout(ws, ctx)
    problems = [d for d in tree["diagnostics"]
                if str(d.get("severity", "error")).lower() == "error"]
    out: dict = {}
    if problems:
        out["problems"] = [{k: d[k] for k in ("message", "pos", "line")
                            if k in d} for d in problems[:10]]
    if a.get("name"):
        return {**out, **drill(ws, a["name"], programs, fields)}
    out["programs"] = []
    for p in programs:
        o = explain.outline(p)
        o["records"] = [
            {"name": f["name"], "section": f["section"],
             "bytes": f["bytes"] * f.get("occurs", 1),
             "fields": sum(f["name"] in g["within"][-1:] for g in fields
                           if g["program"] == p.name)}
            for f in fields if f["program"] == p.name and not f["within"]]
        out["programs"].append(o)
    copies = [c.get("name") or c.get("text") for c in tree["copies"]
              if isinstance(c, dict)]
    if copies:
        out["copybooks"] = list(dict.fromkeys(filter(None, copies)))
    return out


def drill(ws: Workspace, name: str, programs, fields) -> dict:
    key = name.upper().split(" OF ")[0].strip()
    found = []
    for p in programs:
        facts = explain.about(p, name)
        if not facts:
            continue
        for refs in facts.get("data", []):
            for ref in [*refs["changed_at"], *refs["used_at"]]:
                ref["source"] = ws.line(ref["line"])
        if "paragraph" in facts:
            a, b = facts["paragraph"]["lines"]
            facts["paragraph"]["source"] = "\n".join(
                ws.text.splitlines()[a - 1:b][:200])
        rows = [f for f in fields if f["program"] == p.name and
                (f["name"].upper() == key
                 or key in (w.upper() for w in f["within"]))]
        if rows:
            facts["layout"] = [
                {k: v for k, v in f.items() if k not in ("program", "section")
                 and v != []} for f in rows[:150]]
        found.append({"program": p.name, **facts})
    if not found:
        names = {i["name"].upper() for p in programs
                 for _, i, _ in explain.items(p) if i["name"]} | \
            {q.name.upper() for p in programs for q in p.paragraphs}
        near = difflib.get_close_matches(key, names, 3)
        raise ToolError(f"no paragraph or data item named {name}"
                        + (f". Close: {', '.join(near)}" if near else ""))
    return {"name": key, "found": found}


def trace_field(ws: Workspace, a: dict, ctx) -> dict:
    """cobrewind records a run of a cobol2rust build and is asked who did it."""
    if ws.free:
        raise ToolError("tracing needs fixed-format source")
    if ws.modules:
        raise ToolError("tracing works on one program, without `modules`")
    compilers.need("cobol2rust")
    toolbox.ensure("cobrewind")
    ctx.progress("Recording a run")
    out = ws.dir / "trace"
    where = ws.dir / "run"
    where.mkdir()
    for file, text in (a.get("files") or {}).items():
        workspace.write_text(where / workspace.safe_name(file), text)
    env = toolbox.env()
    if ws.include_flags:
        # cobrewind has no -I, but takes a whole command for cobol2rust.
        env["COBREWIND_COBOL2RUST"] = shlex.join(
            [sys.executable, str(toolbox.ensure("cobol2rust")),
             *ws.include_flags])
    given = ws.dir / "stdin.txt"
    given.write_text(a.get("stdin", ""))
    timeout = a.get("timeout_seconds", 10)
    r = runner.run([*toolbox.argv("cobrewind"), "record", str(ws.main), "-o",
                    str(out), "--stdin", str(given), "--",
                    *(a.get("args") or [])], cwd=where, env=env,
                   timeout=timeout + 90, ctx=ctx)
    trace = out / (ws.main.stem + ".trace")
    if not trace.is_file():
        why = re.findall(r"^error: .*$", r.stderr, re.M)
        raise ToolError("cobol2rust, which records the run, cannot compile"
                        " this program: " + (why[0] if why else
                                             tidy(ws, r.stderr)[-500:]))
    asked = toolbox.run("cobrewind", ["who", str(trace), a["field"], "--all"],
                        timeout=60, ctx=ctx)
    if asked.returncode:
        raise ToolError(tidy(ws, asked.stderr).replace("cobrewind: ", ""))
    changes = read_changes(asked.stdout, ws)
    result: dict = {"field": a["field"], "times_changed": len(changes),
                    "changes": changes[-50:], "stdout": r.stdout[-4000:]}
    if len(changes) > 50:
        result["note"] = "Only the last 50 changes are shown."
    if not changes:
        result["note"] = tidy(ws, asked.stdout) or "It never changed."
    return result


STEP = re.compile(r"^step (\d+), line (\d+)(?: in ([^:]+))?: (.*)$")
CHANGE = re.compile(r'^\s+(\S.*?): (".*") -> (".*")$')


def read_changes(text: str, ws: Workspace) -> list[dict]:
    out: list[dict] = []
    at: dict = {}
    for line in text.splitlines():
        if m := STEP.match(line):
            at = {"step": int(m[1]), "line": int(m[2]),
                  "source": ws.line(int(m[2]))}
            if m[3]:
                at["paragraph"] = m[3]
        elif m := CHANGE.match(line):
            out.append({**at, "item": m[1], "from": m[2][1:-1],
                        "to": m[3][1:-1]})
    return sorted(out, key=lambda c: c["step"])


def reduce_cobol(ws: Workspace, a: dict, ctx) -> dict:
    kind = a["problem"]
    names = a.get("compilers") or (
        ["gnucobol", "cobol2rust"] if reducing.NEEDS[kind] == 2
        else ["gnucobol"])
    for n in names:
        compilers.need(n)
        if n == "cobol2rust":
            toolbox.ensure(n)
    q = {"problem": kind, "compilers": names, "match": a.get("match"),
         "stdin": a.get("stdin", ""),
         "run_seconds": a.get("timeout_seconds", 5)}
    return reducing.reduce(ws, q, a.get("budget_seconds", 45),
                           max(1, (os.cpu_count() or 2)), ctx)


def toolchain(a: dict, ctx) -> dict:
    out: dict = {"server": f"cobol-mcp {__version__}", "compilers": {}}
    for name in compilers.NAMES:
        path = compilers.command(name)
        if not path:
            out["compilers"][name] = {"installed": False,
                                      "how": compilers.INSTALL[name]}
        else:
            out["compilers"][name] = {"installed": True}
            if name != "ferrobol":  # it has no --version
                r = runner.run([path, "--version"], timeout=20, ctx=ctx)
                out["compilers"][name]["version"] = corn.first_line(
                    r.stdout or r.stderr)
    out["tools"] = {
        t.name: {"about": t.about, "ready": corn.is_ready(t)}
        for t in corn.TOOLS.values() if t.name != "cobpkg"}
    if not all(t["ready"] for t in out["tools"].values()):
        out["note"] = ("Tools that aren't ready are fetched and built the"
                       " first time something needs them, which can take a"
                       " few minutes. `cobol-mcp setup` does it now.")
    return out


# --------------------------------------------------------------------------
# The list
# --------------------------------------------------------------------------

CUTLASS_HELP = """\
Run unit tests against a program's paragraphs, without changing the program. \
Tests are COBOL in cutlass's .cut format, merged into the program, so they \
can MOVE into its data and PERFORM its paragraphs directly:

       TESTSUITE "Payroll"
       BEFORE-EACH
           INITIALIZE WS-REC
       TESTCASE "overtime is time and a half"
           MOVE 50 TO WS-HOURS
           PERFORM COMPUTE-PAY
           EXPECT WS-PAY TO BE 550.00
           EXPECT WS-OVERTIME TO BE TRUE
       TESTCASE "no file is read"
           MOCK PARAGRAPH READ-RATE
               MOVE 10 TO WS-RATE
           END-MOCK
           PERFORM MAIN-CALC
           EXPECT WS-PAY > 0

EXPECT also takes NOT TO BE, TO BE NUMERIC, and any COBOL condition. Data is \
not reset between tests; BEFORE-EACH is for that. A paragraph that reaches \
STOP RUN ends its test with an error. Set coverage to also learn which lines \
and branches the tests never reach."""

TOOLS = [
    Tool("compile_cobol", "Compile COBOL",
         "Check a COBOL program with a real compiler, with all warnings on,"
         " without running it. Returns each error and warning with its line"
         " number and source line. gnucobol is the reference; the others"
         " show whether a program is portable.",
         {**PROGRAM, **MODULES, "compiler": COMPILER,
          "standard": {"type": "string", "enum": list(compilers.STANDARDS),
                       "description": "GnuCOBOL dialect (cobc -std)."}},
         compile_cobol),
    Tool("run_cobol", "Run COBOL",
         "Compile a COBOL program and run it. Returns what it displayed, its"
         " exit code, and any files it wrote. Out-of-range subscripts,"
         " non-numeric data in arithmetic and similar mistakes stop it with a"
         " message naming the line. It runs in an empty temporary directory"
         " that holds only `files`.",
         {**PROGRAM, **MODULES, **RUNNING,
          "files": {"type": "object", "additionalProperties": {
              "type": "string"}, "description": "Data files to put in the"
              " program's directory first, as name to text."},
          "compiler": COMPILER,
          "standard": {"type": "string", "enum": list(compilers.STANDARDS),
                       "description": "GnuCOBOL dialect (cobc -std)."}},
         run_cobol, runs_code=True),
    Tool("test_cobol", "Unit-test COBOL", CUTLASS_HELP,
         {**PROGRAM, "suite": {"type": "string", "description":
                               "The tests' text. This or `suite_path`."},
          "suite_path": {"type": "string", "description": "A .cut file."},
          "coverage": {"type": "boolean", "description":
                       "Also measure coverage (default false; slower)."},
          "compiler": COMPILER,
          "timeout_seconds": RUNNING["timeout_seconds"]},
         test_cobol, runs_code=True),
    Tool("lint_cobol", "Lint COBOL",
         "Look for likely mistakes in a program that compiles: compiler"
         " warnings, numbers read through a REDEFINES or a CALL parameter"
         " whose bytes were last written as something else, and data that"
         " nothing uses.",
         PROGRAM, lint_cobol),
    Tool("explain_cobol", "Explain COBOL",
         "Facts for understanding a program. Without `name`: every paragraph"
         " with its lines, what it PERFORMs, CALLs, GOes TO, the files it"
         " uses and the data it changes, where control falls through into the"
         " next paragraph, paragraphs that never run, and each record's size"
         " in bytes. With `name`: for a paragraph, its source and who gets"
         " there; for a data item, every statement that changes or uses it"
         " (also through its group or a REDEFINES) and its byte layout.",
         {**PROGRAM, "name": {"type": "string", "description":
                              "A paragraph, section or data item to look"
                              " into."}},
         explain_cobol),
    Tool("trace_cobol_field", "Trace a COBOL field",
         "Run a program once and list every change to one data item, in"
         " order: the line, the paragraph, the old and the new value. Finds"
         " where a wrong value came from. Works on programs cobol2rust can"
         " compile: no CALL, and no ACCEPT from the keyboard.",
         {**PROGRAM, **RUNNING, "field": {
             "type": "string", "description": 'e.g. "WS-TOTAL", "WS-ID OF'
             ' WS-ACCOUNT" or "WS-AMT(4)"'},
          "files": {"type": "object", "additionalProperties": {
              "type": "string"}, "description": "Data files to put in the"
              " program's directory first, as name to text."}},
         trace_field, required=("field",), runs_code=True),
    Tool("compare_cobol_compilers", "Compare COBOL compilers",
         "Build and run one program with several COBOL compilers and say"
         " whether they agree, with the first line that differs. When they"
         " don't, either a compiler has a bug or the program relies on"
         " undefined behaviour. Compilers that turn the program down are in"
         " `rejected_by` and don't count.",
         {**PROGRAM, **RUNNING, "compilers": {
             "type": "array", "items": COMPILER, "description":
             "Default: every one that is installed."}},
         compare, runs_code=True),
    Tool("reduce_cobol", "Reduce COBOL",
         "Shrink a program to the smallest one that still shows a problem,"
         " for a bug report or to see the cause. `problem` says what to keep:"
         " `rejected` (a compiler gives an error), `crash` (it compiles, then"
         " fails while running), `output` (what it prints matches `match`),"
         " `disagree` (two compilers' builds print different things),"
         " `only_one_rejects` (the first compiler accepts it, the second"
         " doesn't). The message or the kind of difference is held fixed, so"
         " it can't turn into another problem. If time runs out you get the"
         " smallest so far; pass that back in to go on. Fixed-format source"
         " reduces much better than free.",
         {**PROGRAM, "problem": {"type": "string",
                                 "enum": list(reducing.NEEDS)},
          "compilers": {"type": "array", "items": COMPILER, "description":
                        "One for rejected, crash and output (default"
                        " gnucobol); two for the others (default gnucobol,"
                        " cobol2rust)."},
          "match": {"type": "string", "description": "Regular expression the"
                    " error message or output must match. Needed for"
                    " `output`; otherwise it defaults to the first message"
                    " the program gives now."},
          "stdin": RUNNING["stdin"],
          "timeout_seconds": {**RUNNING["timeout_seconds"], "description":
                              "Time limit for one run of the program"
                              " (default 5)."},
          "budget_seconds": {"type": "number", "minimum": 5, "maximum": 600,
                             "description": "Time for the whole reduction"
                             " (default 45)."}},
         reduce_cobol, required=("problem",), runs_code=True),
    Tool("cobol_toolchain", "COBOL toolchain",
         "Which COBOL compilers and tools are installed on the server's"
         " computer, their versions, and how to get what's missing.",
         {}, toolchain),
]
BY_NAME = {t.name: t for t in TOOLS}


def call(name: str, args: dict, opener: Opener, ctx: runner.Context) -> dict:
    """Run a tool. ToolError for anything the model should hear about."""
    tool = BY_NAME[name]
    problem = invalid(args, schema(tool.properties, tool.required))
    if problem:
        raise ToolError(problem)
    with toolbox.reporting_to(ctx):
        if tool.handler is toolchain:
            return toolchain(args, ctx)
        ws = opener.open(args)
        try:
            if tool.handler is test_cobol:
                return test_cobol(ws, args, ctx, opener)
            return tool.handler(ws, args, ctx)
        finally:
            workspace.close(ws)


TYPES = {"string": str, "object": dict, "array": list, "boolean": bool,
         "number": (int, float)}


def invalid(value, rule: dict, where: str = "") -> str | None:
    """The part of JSON Schema the tools above use. None if value is valid."""
    label = f"`{where}`" if where else "the arguments"
    kind = rule["type"]
    if not isinstance(value, TYPES[kind]) or \
            kind == "number" and isinstance(value, bool):
        return f"{label} must be of type {kind}"
    if "enum" in rule and value not in rule["enum"]:
        return f"{label} must be one of: {', '.join(rule['enum'])}"
    if kind == "number":
        low, high = rule.get("minimum"), rule.get("maximum")
        if low is not None and value < low or high is not None \
                and value > high:
            return f"{label} must be from {low} to {high}"
    if kind == "array":
        for i, v in enumerate(value):
            if bad := invalid(v, rule["items"], f"{where}[{i}]"):
                return bad
    if kind == "object":
        known = rule.get("properties", {})
        extra = rule.get("additionalProperties")
        for k in rule.get("required", ()):
            if k not in value:
                return f"`{k}` is required"
        for k, v in value.items():
            if k not in known and extra is False:
                return (f"there is no argument `{k}`; there is:"
                        f" {', '.join(known) or 'none'}")
            sub = known.get(k) or extra
            if bad := invalid(v, sub, f"{where}.{k}" if where else k):
                return bad
    return None
