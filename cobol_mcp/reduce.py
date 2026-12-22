# SPDX-License-Identifier: MIT
"""Shrink a program while it still shows a problem, with cobreduce.

cobreduce asks a script about each candidate. That script is this file, run
on its own by cobreduce with the question in a JSON file named by
$COBOL_MCP_QUESTION. It also keeps the smallest program that said yes, so
running out of time still gives an answer.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

if not __package__:  # run by cobreduce as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "cobol_mcp"

from . import compilers, runner, toolbox, workspace  # noqa: E402
from .workspace import ToolError, Workspace  # noqa: E402

# cobc says these about programs whose behaviour isn't defined. A reduction
# that wanders into one no longer shows the problem it started from.
UNDEFINED = re.compile(r"value size exceeds data size|value does not fit"
                       r"|has no.*value|uninitiali[sz]ed", re.I)
NEEDS = {"rejected": 1, "output": 1, "crash": 1, "disagree": 2,
         "only_one_rejects": 2}


def pin(message: str) -> str:
    """A regex for the same message about other names and numbers: reducing
    renames data and shrinks literals."""
    out = re.sub(r"\\([ #&~'\"-])", r"\1", re.escape(message))
    out = re.sub(r"'(?:[^']*)'", "'.*'", out)
    out = re.sub(r'"(?:[^"]*)"', '".*"', out)
    return re.sub(r"\d+", r"\\d+", out)


def shape(a: str, b: str) -> list[str]:
    """What the first difference looks like, whatever the values are."""
    x, y = a.splitlines(), b.splitlines()
    for i in range(max(len(x), len(y))):
        p = x[i] if i < len(x) else "<nothing>"
        q = y[i] if i < len(y) else "<nothing>"
        if p != q:
            return [s if s == "<nothing>" else
                    re.sub(r"\d+", "9", re.sub(r"[A-Za-z]+", "A", s)).strip()
                    for s in (p, q)]
    return ["", ""]


def examine(ws: Workspace, q: dict, ctx=None) -> tuple[bool, dict]:
    """Does the program show the problem? And what did it look like?"""
    kind, names = q["problem"], q["compilers"]
    match = re.compile(q["match"], re.M) if q.get("match") else None
    limit = q["run_seconds"]

    def make(name):
        return compilers.build(ws, name, timeout=60, ctx=ctx,
                               warnings=kind != "rejected",
                               link=kind != "rejected", quick=True)

    def go(built):
        return compilers.execute(ws, built, stdin=q["stdin"], timeout=limit,
                                 ctx=ctx)

    if kind == "rejected":
        b = make(names[0])
        if b.ok:
            return False, {"why": f"{names[0]} accepts the program"}
        return _turned_down(match, q.get("also"),
                            [e["message"] for e in b.errors] or [b.output])

    if kind == "only_one_rejects":
        good, bad = make(names[0]), make(names[1])
        if not good.ok:
            return False, {"why": f"{names[0]} rejects the program too"}
        if bad.ok:
            return False, {"why": f"{names[1]} accepts the program"}
        return _turned_down(match, q.get("also"),
                            [e["message"] for e in bad.errors]
                            or [bad.output])

    first = make(names[0])
    if not first.ok:
        return False, {"why": f"{names[0]} does not compile the program:"
                       f" {_first(first)}"}
    ran = go(first)
    if ran.timed_out:
        return False, {"why": f"the program ran past {limit:g} seconds"}

    if kind == "output":
        text = ran.stdout + ran.stderr
        if match is None:
            return False, {"why": "an `output` problem needs `match`"}
        m = match.search(text)
        return bool(m), {"match": q["match"], "saw": m.group(0)} if m \
            else {"why": "the output does not match", "output": text[-2000:]}

    if kind == "crash":
        if ran.returncode == 0:
            return False, {"why": "the program ends normally"}
        said = ran.stderr.strip().splitlines()
        return _said(match, said or [ran.signal
                                     or f"exit status {ran.returncode}"],
                     strip=True)

    # disagree: both must be healthy, or it's a different problem
    if ran.returncode != 0:
        return False, {"why": f"with {names[0]} the program fails:"
                       f" {ran.stderr.strip()[-300:]}"}
    if any(UNDEFINED.search(d["message"]) for d in first.diagnostics):
        return False, {"why": "cobc warns that a value does not fit, so the"
                       " compilers may both be right"}
    second = make(names[1])
    if not second.ok:
        return False, {"why": f"{names[1]} does not compile the program:"
                       f" {_first(second)}"}
    other = go(second)
    if other.returncode != 0:
        return False, {"why": f"with {names[1]} the program fails:"
                       f" {other.stderr.strip()[-300:]}"}
    if other.stdout == ran.stdout:
        return False, {"why": "both print the same"}
    found = shape(ran.stdout, other.stdout)
    if q.get("shape") and found != q["shape"]:
        return False, {"why": "they differ in another way"}
    return True, {"shape": found}


def _first(b: compilers.Build) -> str:
    return b.errors[0]["message"] if b.errors else b.output[:300]


def _turned_down(match, also, messages: list[str]) -> tuple[bool, dict]:
    """A smaller program may lose errors, but not gain new ones."""
    shows, facts = _said(match, messages)
    if shows and also is None:
        facts["also"] = sorted({pin(m) for m in messages})
    elif shows:
        for m in messages:
            if not match.search(m) and not any(re.fullmatch(p, m, re.S)
                                               for p in also):
                return False, {"why": "it has a new error", "saw": m}
    return shows, facts


def _said(match, messages: list[str], strip=False) -> tuple[bool, dict]:
    if match is None:
        text = messages[0]
        if strip:  # libcob: prog.cbl:12: error: ...
            text = re.sub(r"^(libcob: )?(\S+:\d+: )?", "", text)
        return True, {"match": pin(text.splitlines()[0] if text else ""),
                      "saw": text}
    for m in messages:
        if match.search(m):
            return True, {"match": match.pattern, "saw": m}
    return False, {"why": "it fails with another message", "saw": messages[0]}


def reduce(ws: Workspace, q: dict, seconds: float, jobs: int,
           ctx: runner.Context) -> dict:
    if len(q["compilers"]) != NEEDS[q["problem"]]:
        n = NEEDS[q["problem"]]
        raise ToolError(f"a {q['problem']!r} problem takes exactly {n}"
                        f" compiler{'s' if n > 1 else ''}")
    if ws.modules:
        raise ToolError("reducing works on one program, without `modules`")
    if q.get("match"):
        try:
            re.compile(q["match"])
        except re.error as e:
            raise ToolError(f"`match` is not a regular expression: {e}") \
                from None
    toolbox.ensure("cobreduce")
    ctx.progress("Checking that the program shows the problem")
    shows, facts = examine(ws, q, ctx)
    if not shows:
        raise ToolError("nothing to reduce: " + facts.pop("why")
                        + "".join(f"\n{k}: {v}" for k, v in facts.items()))
    # Hold on to this problem, so it can't turn into an easier one.
    q = {**q, **{k: facts[k] for k in ("match", "shape", "also")
                if k in facts}}
    before = ws.text
    best = ws.dir / "best.cbl"
    shutil.copyfile(ws.main, best)
    question = ws.dir / "question.json"
    question.write_text(json.dumps({
        **q, "best": str(best), "free": ws.free,
        "includes": [str(d) for d in ws.includes]}))
    final = ws.dir / "final.cbl"
    ctx.progress("Reducing")
    r = runner.run(
        [*toolbox.argv("cobreduce"), str(Path(__file__).resolve()),
         str(ws.main), "-o", str(final), "-j", str(jobs), "--quiet",
         "--timeout", str(int(q["run_seconds"]) * 2 + 60)],
        cwd=ws.dir, timeout=seconds, ctx=ctx,
        env={**toolbox.env(), "COBOL_MCP_QUESTION": str(question),
             "TMPDIR": str(ws.dir)})
    if r.returncode not in (0, None):
        raise ToolError("cobreduce failed: " + r.stderr.strip()[-800:])
    result = workspace.read_text(best if r.timed_out else final)
    workspace.write_text(ws.main, result)
    if not examine(ws, q, ctx)[0]:  # never hand back an unchecked program
        raise ToolError("the reduced program does not show the problem every"
                        " time, so it may depend on timing or on"
                        " uninitialised data")
    out = {"source": result, "lines": [count(before), count(result)],
           "bytes": [len(before), len(result)], "seconds": r.seconds,
           "finished": not r.timed_out, "problem": q["problem"]}
    out.update({k: facts[k] for k in ("saw", "match") if k in facts})
    if r.timed_out:
        out["next"] = ("Time ran out. This is the smallest version so far;"
                       " pass it as `source` to go on from here.")
    return out


def count(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip())


def follow_parent(ctx: runner.Context) -> None:
    """Stop when cobreduce does: out of time, or the client cancelled."""
    parent = os.getppid()
    while os.getppid() == parent:
        time.sleep(0.3)
    ctx.cancel()
    os._exit(1)


def main() -> int:
    """cobreduce's test: exit 0 if the candidate shows the problem."""
    ctx = runner.Context()
    threading.Thread(target=follow_parent, args=(ctx,), daemon=True).start()
    q = json.loads(Path(os.environ["COBOL_MCP_QUESTION"]).read_text())
    candidate = next(Path.cwd().glob("*.cbl"))
    text = workspace.read_text(candidate)
    ws = Workspace(Path.cwd(), candidate, candidate.name, q["free"],
                   includes=[Path(d) for d in q["includes"]])
    try:
        shows, _ = examine(ws, q, ctx)
    except (ToolError, runner.Cancelled):
        return 1
    if not shows:
        return 1
    best = Path(q["best"])
    if len(text) < best.stat().st_size:
        fd, tmp = tempfile.mkstemp(dir=best.parent)
        os.close(fd)
        shutil.copyfile(candidate, tmp)
        if Path(tmp).stat().st_size < best.stat().st_size:
            os.replace(tmp, best)  # a race here only costs a few bytes
        else:
            os.unlink(tmp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
