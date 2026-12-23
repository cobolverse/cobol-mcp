#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build the website into build/site.

Every answer on the page is one the tools gave while this ran, on examples/.
It fails if an answer stops showing what the page says it shows.

  python3 site/build.py        needs what make e2e needs
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cobol_mcp import __version__, runner, tools  # noqa: E402
from cobol_mcp.workspace import Opener  # noqa: E402

SITE = ROOT / "site"
OUT = ROOT / "build" / "site"
EXAMPLES = ROOT / "examples"
WIDTH = 66


@dataclass
class Scene:
    question: str
    tool: str
    arguments: dict
    says: str                              # {} is filled in by facts()
    marks: Callable[[dict], list[int]]     # the lines the answer is about
    facts: Callable[[dict], dict]          # raises if it isn't true any more
    source: str = ""                       # shown in place of the file
    after: Callable[[dict], str] | None = None
    answer: dict = field(default_factory=dict)


def lines_of(items: list[dict]) -> list[int]:
    return [i["line"] for i in items]


def must(true: object, answer: dict) -> None:
    if not true:
        raise SystemExit("site: an example no longer shows what the page"
                         f" says:\n{json.dumps(answer, indent=1)[:3000]}")


def check(test: Callable[[dict], object],
          give: Callable[[dict], dict] = lambda a: {}) -> Callable:
    def facts(answer: dict) -> dict:
        must(test(answer), answer)
        return give(answer)
    return facts


BROKEN = (EXAMPLES / "payroll.cbl").read_text().replace(
    "PAY-GROSS TO WS-OUT", "PAY-GROSS TO WS-OOT")

SCENES = [
    Scene("What does this program do?", "explain_cobol",
          {"path": "payroll.cbl"},
          "It is read by a parser, not by eye. Nothing ever performs"
          " REPORT-YEAR, so those two lines are dead.",
          lambda a: [n for p in a["programs"][0]["paragraphs"]
                     if p["name"] in a["programs"][0]["never_run"]
                     for n in range(p["lines"][0], p["lines"][1] + 1)],
          check(lambda a: a["programs"][0]["never_run"] == ["REPORT-YEAR"])),
    Scene("I edited it. Does it still compile?", "compile_cobol",
          {"path": "payroll.cbl"},
          "Each error comes with its line and the source on it, so the fix"
          " goes in the right place.",
          lambda a: lines_of(a["diagnostics"]),
          check(lambda a: not a["compiles"]), source=BROKEN),
    Scene("Is overtime right?", "test_cobol",
          {"path": "payroll.cbl", "suite_path": "payroll.cut",
           "coverage": True},
          "Unit tests on one paragraph, without changing the program."
          " {passed} pass. The marked lines are the ones no test ran.",
          lambda a: a["coverage"]["lines_not_run"],
          check(lambda a: a["passed"] == 2 and not a["failed"],
                lambda a: {"passed": a["passed"]})),
    Scene("Where does 973.75 come from?", "trace_cobol_field",
          {"path": "payroll.cbl", "field": "PAY-GROSS"},
          "The run is recorded, and every change to the field is on the"
          " list: the plain pay on line 20, the overtime on line 25.",
          lambda a: lines_of(a["changes"]),
          check(lambda a: lines_of(a["changes"]) == [20, 25]
                and a["changes"][-1]["to"] == "973.75")),
    Scene("Is it safe to move to another compiler?",
          "compare_cobol_compilers", {"path": "payroll.cbl"},
          "{n} compilers build it and run it. Same output, to the byte.",
          lambda a: [],
          check(lambda a: a["agree"], lambda a: {
              "n": {2: "Two", 3: "Three", 4: "Four"}[sum(
                  r["compiles"] for r in a["results"])]})),
    Scene("This one dies. Why?", "run_cobol", {"path": "stock.cbl"},
          "The run stops at the line that reads day 8 of a 7-day week.",
          lambda a: [int(re.search(r"stock\.cbl:(\d+): error", a["stderr"])
                         .group(1))],
          check(lambda a: "out of bounds: 8" in a["stderr"])),
    Scene("Anything else wrong with it?", "lint_cobol",
          {"path": "stock.cbl"},
          "A date that no statement ever reads or writes.",
          lambda a: lines_of(a["findings"]),
          check(lambda a: len(a["findings"]) == 1)),
    Scene("Make it small enough for a bug report.", "reduce_cobol",
          {"path": "stock.cbl", "problem": "crash", "budget_seconds": 40},
          "{before} lines went in, {after} came out, and it still dies of the"
          " same subscript. The listing shows what is left.",
          lambda a: [],
          check(lambda a: a["lines"][1] < 15, lambda a: {
              "before": a["lines"][0], "after": a["lines"][1]}),
          after=lambda a: a["source"]),
]


def pretty(value: object, indent: int = 0, room: int = WIDTH) -> str:
    """JSON with short things kept on one line."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value \
            or len(flat) + indent <= room:
        return flat
    pad = " " * (indent + 1)
    if isinstance(value, dict):
        rows = [f"{pad}{json.dumps(k)}: "
                + pretty(v, indent + 1, room - len(k) - 4)
                for k, v in value.items()]
        return "{\n" + ",\n".join(rows) + "\n" + " " * indent + "}"
    rows = [pad + pretty(v, indent + 1, room) for v in value]
    return "[\n" + ",\n".join(rows) + "\n" + " " * indent + "]"


def listing(name: str, text: str, marks: list[int]) -> str:
    out = []
    for n, line in enumerate(text.rstrip("\n").split("\n"), 1):
        # The first six columns are for sequence numbers, and empty here.
        code = html.escape(line[6:] if not line[:6].strip() else line)
        mark = ' class="mark"' if n in marks else ""
        out.append(f'<li{mark}><span class="n">{n}</span>'
                   f"<code>{code or ' '}</code></li>")
    return (f'<div class="listing"><p class="paper-head"><span>{name}</span>'
            f"<span>{len(out)} lines</span></p>\n<ol>{''.join(out)}</ol></div>")


def scene_html(i: int, s: Scene) -> str:
    call = {k: v for k, v in s.arguments.items() if k != "budget_seconds"}
    name = s.arguments["path"]
    text = s.source or (EXAMPLES / name).read_text()
    if s.after:
        name, text = f"{name}, reduced", s.after(s.answer)
    shown = dict(s.answer)
    shown.pop("source", None) if s.after else None
    marks = s.marks(s.answer)
    opened = "" if marks or s.after else " open"
    said = s.says.format(**s.facts(s.answer))
    args = " ".join(
        f'<span class="arg">{html.escape(k)}: {html.escape(json.dumps(v))}'
        "</span>" for k, v in call.items())
    return f"""\
<section class="scene" id="q{i}" aria-labelledby="t{i}">
  <div class="ask">
    <h3 id="t{i}">{html.escape(s.question)}</h3>
    <p class="call"><b>{s.tool}</b> {args}</p>
    <p>{html.escape(said)}</p>
  </div>
  {listing(name, text, marks)}
  <details class="answer"{opened}><summary>The whole answer, as the model gets it</summary>
  <pre tabindex="0">{html.escape(pretty(shown))}</pre></details>
</section>"""


def tool_rows() -> str:
    rows = []
    for t in tools.TOOLS:
        first = re.split(r"(?<=[a-z)])[.:](?:\s|$)", t.description)[0]
        rows.append(f"<div><dt>{t.name}</dt>"
                    f"<dd>{html.escape(first.strip())}.</dd></div>")
    return "\n".join(rows)


def main() -> int:
    opener = Opener([EXAMPLES])
    for s in SCENES:
        print(f"site: {s.tool}", file=sys.stderr)
        arguments = dict(s.arguments)
        if s.source:
            copybook = (EXAMPLES / "copy" / "PAYREC.cpy").read_text()
            del arguments["path"]
            arguments.update(source=s.source, copybooks={"PAYREC": copybook})
        s.answer = tools.call(s.tool, arguments, opener, runner.Context())
    chain = tools.call("cobol_toolchain", {}, opener, runner.Context())
    versions = ", ".join(
        re.sub(r"\s*\(.*", "", c["version"].replace("cobc (GnuCOBOL)",
                                                    "GnuCOBOL"))
        for n, c in chain["compilers"].items()
        if n in ("gnucobol", "gcobol") and c.get("version"))
    page = (SITE / "index.html").read_text()
    for key, value in {
            "SCENES": "\n".join(scene_html(i, s)
                                for i, s in enumerate(SCENES, 1)),
            "CHOICES": "\n".join(
                f'<li><a href="#q{i}">{html.escape(s.question)}</a></li>'
                for i, s in enumerate(SCENES, 1)),
            "TOOLS": tool_rows(), "COUNT": str(len(tools.TOOLS)),
            "VERSION": __version__, "BUILT": versions}.items():
        page = page.replace(f"@@{key}@@", value)
    must("@@" not in page, {"left over": page.count("@@")})
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    (OUT / "index.html").write_text(page)
    for name in ("style.css", "app.js", "og.png"):
        if (SITE / name).exists():
            shutil.copyfile(SITE / name, OUT / name)
    print(f"site: build/site, {len(page):,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
