# SPDX-License-Identifier: MIT
"""Facts about a program, from its syntax tree and its record layout.

This doesn't explain anything by itself. It gives a model what it otherwise
has to guess at from COBOL source: which paragraphs run into which, what each
one changes, and where every field sits.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Where a statement's syntax tree keeps the items it changes.
WRITES = {
    "Accept": ("target",), "Move": ("to",), "Add": ("to", "giving"),
    "Subtract": ("from", "giving"), "Multiply": ("by", "giving"),
    "Divide": ("targets", "giving", "remainder"), "Compute": ("targets",),
    "Initialize": ("targets",), "String": ("into", "pointer"),
    "Unstring": ("into", "pointer", "tallying", "counts"),
    "Inspect": ("tallying",), "Set": ("targets",), "Search": ("varying",),
    "Read": ("into",), "Return": ("into",), "Call": ("returning",),
    "Allocate": ("target", "returning"), "Write": ("record",),
    "Rewrite": ("record",), "Release": ("record",),
}
FILE_VERBS = {"Open", "Close", "Read", "Write", "Rewrite", "Delete", "Start",
              "Sort", "Merge", "Release", "Return", "Unlock"}


@dataclass
class Ref:
    name: str
    line: int
    file: int
    write: bool
    verb: str
    paragraph: str = ""


@dataclass
class Paragraph:
    name: str
    section: str
    line: int
    end: int
    performs: list[str] = field(default_factory=list)
    goes_to: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    refs: list[Ref] = field(default_factory=list)
    stops: bool = False           # control never reaches its end
    ranges: list[tuple[str, str | None]] = field(default_factory=list)


def statements(node):
    """The statements directly inside node, not the ones nested in those."""
    if isinstance(node, dict):
        if "stmt" in node and "pos" in node:
            yield node
        else:
            for v in node.values():
                yield from statements(v)
    elif isinstance(node, list):
        for v in node:
            yield from statements(v)


def is_ident(node) -> bool:
    return isinstance(node, dict) and "qualifiers" in node \
        and "subscripts" in node


def idents(node):
    """Data references in node, leaving out nested statements."""
    if isinstance(node, dict):
        if "stmt" in node and "pos" in node:
            return
        if is_ident(node):
            yield node
        for v in node.values():
            yield from idents(v)
    elif isinstance(node, list):
        for v in node:
            yield from idents(v)


def top_idents(node):
    """Like idents, but not the ones inside a reference's subscripts."""
    if is_ident(node):
        yield node
    elif isinstance(node, dict):
        if not ("stmt" in node and "pos" in node):
            for v in node.values():
                yield from top_idents(v)
    elif isinstance(node, list):
        for v in node:
            yield from top_idents(v)


def written(stmt: dict) -> list[dict]:
    kind = stmt["type"]
    keys = WRITES.get(kind, ())
    if stmt.get("giving"):  # then the other operands are only read
        keys = ("giving", "remainder")
    out = [i for key in keys
           for i in top_idents(stmt.get(key))]
    if kind == "Inspect":
        # TALLYING counts into its first item; REPLACING changes the subject.
        out = [t["counter"] for t in stmt["tallying"]
               if is_ident(t.get("counter"))]
        if stmt["replacing"] or stmt["converting"]:
            out += top_idents(stmt["target"])
    elif kind == "Perform":
        k = stmt["kind"]
        out = [c["var"] for c in k.get("clauses", [])]
    elif kind == "Call":
        out += [i for a in stmt["using"] if a.get("mode") == "Reference"
                for i in top_idents(a)]
    return out


def nested(stmt: dict):
    for v in stmt.values():
        yield from statements(v)


def literal(operand) -> str:
    if isinstance(operand, dict) and operand.get("type") == "Literal":
        return str(operand["lit"].get("value") or operand["lit"]["text"])
    names = [i["name"] for i in top_idents(operand)]
    return f"(the program named in {names[0]})" if names else "?"


def add(items: list, value) -> None:
    if value not in items:
        items.append(value)


def terminal(s: dict) -> bool:
    """Does control never get past this statement?"""
    stmt, kind = s["stmt"], s["stmt"]["type"]
    if kind == "Stop":
        return stmt["kind"].get("type") != "Literal" \
            if isinstance(stmt["kind"], dict) else True
    if kind == "GoBack":
        return True
    if kind == "Exit":
        return stmt["kind"].get("type") == "Program"
    if kind == "GoTo":
        return not stmt["depending"]
    if kind == "If":
        branches = [stmt["then"], stmt.get("otherwise")]
        return all(b and terminal_list(list(statements(b)))
                   for b in branches)
    if kind == "Evaluate":
        # Stacked WHENs share the body of the last one, and come with none.
        bodies = [w["body"] for w in stmt["whens"] if w["body"]]
        return stmt["other"] is not None and all(
            terminal_list(b) for b in [*bodies, stmt["other"]])
    return False


def terminal_list(body: list[dict]) -> bool:
    return any(terminal(s) for s in body)


class Program:
    def __init__(self, ast: dict, last_line: int):
        self.name = ast["name"]
        self.line = ast["pos"]["line"]
        self.paragraphs: list[Paragraph] = []
        self.alters = False
        proc = ast.get("procedure") or {}
        self.declaratives = 0
        for kind in ("declaratives", "sections"):
            for sec in proc.get(kind, []):
                for i, p in enumerate(sec["paragraphs"]):
                    name = p["name"] or (sec["name"] if i == 0 else "") \
                        or "(start)"
                    line = p["pos"]["line"]
                    self.paragraphs.append(
                        self._paragraph(p, name, sec["name"], line))
            if kind == "declaratives":
                self.declaratives = len(self.paragraphs)
        for a, b in zip(self.paragraphs, self.paragraphs[1:]):
            a.end = max(a.line, b.line - 1)
        if self.paragraphs:
            self.paragraphs[-1].end = max(last_line, self.paragraphs[-1].line)
        self.data = ast["data"]
        self.files = {f["name"]: f for f in self.data["files"]
                      if f.get("name")}
        self.reached, self.falls = self._flow()

    def _paragraph(self, p: dict, name: str, section: str,
                   line: int) -> Paragraph:
        out = Paragraph(name, section, line, line)
        top = [s for se in p["sentences"] for s in se["statements"]]
        out.stops = terminal_list(top)
        todo = list(top)
        while todo:
            s = todo.pop(0)
            self._statement(s, out)
            todo = list(nested(s["stmt"])) + todo
        out.refs.sort(key=lambda r: (r.file, r.line))
        return out

    def _statement(self, s: dict, out: Paragraph) -> None:
        stmt, kind = s["stmt"], s["stmt"]["type"]
        writes = written(stmt)
        ids = {id(i) for i in writes}
        for i in [*writes, *(i for i in idents(stmt) if id(i) not in ids)]:
            out.refs.append(Ref(i["name"].upper(), i["pos"]["line"],
                                i["pos"]["file"], id(i) in ids,
                                kind.upper(), out.name))
        if kind == "Perform" and stmt.get("target"):
            t = stmt["target"]
            add(out.performs, t["from"] + (f" THRU {t['thru']}"
                                           if t["thru"] else ""))
            add(out.ranges, (t["from"], t["thru"]))
        elif kind in ("Sort", "Merge"):
            for side in ("input", "output"):
                t = stmt.get(side)
                t = t.get("target", t) if isinstance(t, dict) else None
                if t and t.get("from"):
                    add(out.performs, t["from"])
                    add(out.ranges, (t["from"], t.get("thru")))
        elif kind == "GoTo":
            for t in stmt["targets"]:
                add(out.goes_to, t)
        elif kind == "Alter":
            self.alters = True
        elif kind == "Call":
            add(out.calls, literal(stmt["program"]))
        if kind in FILE_VERBS:
            for f in file_names(stmt):
                add(out.files, f"{kind.upper()} {f}")

    def _index(self, name: str) -> tuple[int, int] | None:
        """The paragraphs a name stands for: one, or a whole section."""
        n = name.upper().split(" ")[0]
        section = [i for i, p in enumerate(self.paragraphs)
                   if p.section.upper() == n and n]
        if section:
            return section[0], section[-1]
        for i, p in enumerate(self.paragraphs):
            if p.name.upper() == n:
                return i, i
        return None

    def _flow(self) -> tuple[set[int], list[int]]:
        """Which paragraphs can run, and which run on into the next one.

        Follows control the way COBOL does. A place is a paragraph and the
        end of the PERFORM it is running under (None in the main line):
        control returns only at that end, so a GO TO past it keeps going.
        """
        falls: set[int] = set()
        seen: set[tuple[int, int | None]] = set()
        todo: list[tuple[int, int | None]] = [
            (i, i) for i in range(self.declaratives)]
        if len(self.paragraphs) > self.declaratives:
            todo.append((self.declaratives, None))
        while todo:
            place = todo.pop()
            if place in seen:
                continue
            seen.add(place)
            i, end = place
            p = self.paragraphs[i]
            if not p.stops and i != end and i + 1 < len(self.paragraphs):
                todo.append((i + 1, end))
                if end is None or i > end:
                    falls.add(i)
            for name in p.goes_to:
                if at := self._index(name):
                    todo.append((at[0], end))
            for first, last in p.ranges:
                a, b = self._index(first), self._index(last or first)
                if a and b:
                    todo.append((a[0], b[1]))
        return {i for i, _ in seen}, sorted(falls)


def file_names(stmt: dict) -> list[str]:
    kind = stmt["type"]
    if kind == "Open":
        return [f"{e.get('mode', '')} {f}".strip().upper()
                for e in stmt["entries"]
                for f in e.get("files", [e.get("file")]) if f]
    if kind == "Close":
        return stmt["files"]
    if kind in ("Write", "Rewrite", "Release"):
        return [stmt["record"]["name"]]
    f = stmt.get("file")
    return [f["name"] if isinstance(f, dict) else f] if f else []


def items(program: Program):
    """(section, item, its parents) for every data item."""
    def walk(section, item, parents):
        yield section, item, parents
        for c in item["children"]:
            yield from walk(section, c, [*parents, item])
    d = program.data
    for section, entries in (("WORKING-STORAGE", d["working_storage"]),
                             ("LOCAL-STORAGE", d["local_storage"]),
                             ("LINKAGE", d["linkage"])):
        for i in entries:
            yield from walk(section, i, [])
    for f in d["files"]:
        for i in f.get("records", []):
            yield from walk(f"FILE {f.get('name', '')}", i, [])


def outline(p: Program) -> dict:
    paragraphs = []
    for i, para in enumerate(p.paragraphs):
        entry = {"name": para.name, "lines": [para.line, para.end]}
        if para.section and para.section != para.name:
            entry["section"] = para.section
        for key in ("performs", "goes_to", "calls", "files"):
            if getattr(para, key):
                entry[key] = getattr(para, key)
        changes: list[str] = []
        for r in para.refs:
            if r.write:
                add(changes, r.name)
        if changes:
            entry["changes"] = changes[:40]
        if i in p.falls:
            entry["falls_through_to"] = p.paragraphs[i + 1].name
        paragraphs.append(entry)
    out = {"name": p.name, "line": p.line, "paragraphs": paragraphs}
    never = [q.name for i, q in enumerate(p.paragraphs)
             if i not in p.reached]
    if never:
        out["never_run"] = never
    if p.alters:
        out["warning"] = ("The program uses ALTER, which redirects GO TOs"
                          " while it runs: the control flow here may be"
                          " incomplete.")
    return out


def about(p: Program, name: str) -> dict | None:
    """Everything known about one name: a paragraph or a data item."""
    key = name.upper().split(" OF ")[0].split(" IN ")[0].strip()
    out: dict = {}
    at = p._index(key)
    if at:
        whole = [p.paragraphs[i] for i in range(at[0], at[1] + 1)]
        out["paragraph"] = {
            "lines": [whole[0].line, whole[-1].end],
            "performed_by": users(p, at, lambda q: q.ranges),
            "gone_to_from": users(p, at, lambda q: [
                (g, None) for g in q.goes_to]),
            "fallen_into_from": p.paragraphs[at[0] - 1].name
            if at[0] and at[0] - 1 in p.falls else None,
            "can_run": any(i in p.reached for i in range(at[0], at[1] + 1)),
        }
        out["paragraph"] = {k: v for k, v in out["paragraph"].items()
                            if v not in ([], None)}
    found = [(s, i, par) for s, i, par in items(p)
             if (i["name"] or "").upper() == key]
    if found:
        out["data"] = [data_facts(p, *f) for f in found]
    return out or None


def users(p: Program, at: tuple[int, int], targets) -> list[str]:
    out: list[str] = []
    for q in p.paragraphs:
        for first, last in targets(q):
            a, b = p._index(first), p._index(last or first)
            if a and b and a[0] <= at[0] and b[1] >= at[1]:
                add(out, q.name)
    return out


def data_facts(p: Program, section: str, item: dict,
               parents: list[dict]) -> dict:
    name = item["name"].upper()
    # Changing any of these changes the item's bytes too.
    also: dict[str, str] = {}
    for q in parents:
        if q["name"]:
            also[q["name"].upper()] = "its group"

    def inside(i, why):
        for c in i["children"]:
            if c["name"]:
                also.setdefault(c["name"].upper(), why)
            inside(c, why)
    inside(item, "part of it")
    lineage = {q["name"].upper() for q in [*parents, item] if q["name"]}
    for _, other, _ in items(p):
        target = (other.get("redefines") or "")
        target = (target if isinstance(target, str)
                  else target.get("name", "")).upper()
        if target and target in lineage and other["name"]:
            also.setdefault(other["name"].upper(), "a REDEFINES of it")
            inside(other, "through a REDEFINES")
        mine = item.get("redefines")
        if mine and (other["name"] or "").upper() == str(mine).upper():
            also.setdefault(other["name"].upper(), "what it REDEFINES")
    for f in p.data["files"]:
        if section == f"FILE {f.get('name', '')}":
            break
    else:
        f = None
    changed, used = [], []
    for para in p.paragraphs:
        for r in para.refs:
            where = {"line": r.line, "paragraph": para.name, "verb": r.verb}
            if r.name == name:
                (changed if r.write else used).append(where)
            elif r.write and r.name in also:
                changed.append({**where, "through": r.name,
                                "why": also[r.name]})
    out = {"section": section, "line": item["pos"]["line"],
           "level": item["level"]}
    if item["pos"]["file"]:
        out["in_copybook"] = True
    if parents:
        out["within"] = [q["name"] or "FILLER" for q in parents]
    if f:
        out["filled_by"] = f"READ {f['name']}"
    if item["level"] == 88 and parents:
        out["condition_on"] = parents[-1]["name"]
    for key, refs in (("changed_at", changed), ("used_at", used)):
        out[key] = refs[:60]
        if len(refs) > 60:
            out[key + "_more"] = len(refs) - 60
    return out
