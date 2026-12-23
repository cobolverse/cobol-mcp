#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""corn: the one COBOL command.

Build, test, measure, lint and debug COBOL through a single install. corn
does none of that itself: it fetches the cobolverse tools that do, at commits
that are known to work together, and drives them.

    build, run, test, dependencies   cobpkg, cutlass
    coverage                         cobcov, on cobol2rust
    lint                             cobc, cobredef, cobprune
    time-travel debugging            cobrewind, on cobol2rust
    record layouts, editor support   cobls
    shrinking a compiler bug         cobreduce

One Python file, standard library only (3.11+).
https://github.com/cobolverse/corn
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

__version__ = "0.1.0"

ORG = "https://github.com/cobolverse"
MANIFEST = "cobpkg.toml"
SOURCE_SUFFIXES = {".cbl", ".cob"}
IGNORED_DIRS = {"target", "build", "node_modules", "deps"}


class CornError(Exception):
    """Something the person can act on. Printed without a traceback."""


# --------------------------------------------------------------------------
# The tools, and the commits this version of corn was tested with
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Tool:
    name: str
    rev: str      # 40 hex digits (SHA-1 repository) or 64 (SHA-256)
    entry: str    # what to run, relative to the checkout
    about: str
    build: tuple[str, ...] = ()       # run once in the checkout
    needs: tuple[str, ...] = ()       # commands it can't work without
    uses: tuple[str, ...] = ()        # other tools it calls


CARGO = ("cargo", "build", "--release", "--locked")

TOOLS = {t.name: t for t in (
    Tool("cutlass",
         "8d0cb2ce7bbe70806caad3c05d038e4ed01d2ca82061d25a17e2002f7c6fd21c",
         "cutlass.py",
         "unit tests", needs=("cobc",)),
    Tool("cobpkg",
         "6b159a47182a9f1e200da6b999acebc570fd67ff",
         "cobpkg.py",
         "build, run, test, dependencies", needs=("cobc",), uses=("cutlass",)),
    Tool("cobol2rust",
         "be2598114c3afd05198ee59b0c7dd0b00a35faac",
         "cobol2rust.py",
         "the compiler behind coverage and debugging",
         build=("bash", "tools/get-cobfront.sh"), needs=("rustc", "cargo")),
    Tool("cobcov",
         "8331f907cb3c8b02685600354773be594076d9ba",
         "cobcov.py",
         "coverage", needs=("rustc",), uses=("cobol2rust", "cutlass")),
    Tool("cobrewind",
         "1ffc9160cf21a458517adad49b4e3a91ae3b6638",
         "cobrewind.py",
         "time-travel debugging", needs=("rustc",), uses=("cobol2rust",)),
    Tool("cobredef",
         "df8fc9f61fe33e65ff41fae696c85b5fb5bea7b0",
         "target/release/cobredef",
         "lint: numbers read through the wrong view",
         build=CARGO, needs=("cargo",)),
    Tool("cobprune",
         "89dc9c3b98e9f2e9f8453a312392931a55e6925b4c72612bd29ec988311bdd9b",
         "cobprune.py",
         "lint: data nothing uses"),
    Tool("cobls",
         "364233d0ec8ccfd9411f3bfb230fb88845c47d52",
         "target/release/cobls",
         "record layouts, language server", build=CARGO, needs=("cargo",)),
    Tool("cobreduce",
         "99d295e95fbdfeb1b9d47f200240b16121bbfcea",
         "cobreduce.py",
         "shrink a program that shows a bug"),
)}

SYSTEM_PACKAGES = {
    "apt-get": ["gnucobol3", "git", "gcc", "rustc", "cargo"],
    "dnf": ["gnucobol", "git", "gcc", "rust", "cargo"],
    "brew": ["gnucobol", "git", "rust"],
}


def home() -> Path:
    return Path(os.environ.get("CORN_HOME") or Path.home() / ".corn")


def say(verb: str, text: str) -> None:
    print(f"{verb:>12} {text}", file=sys.stderr, flush=True)


def command_for(tool: str) -> str:
    """The executable a tool's `needs` name stands for: $COBC may move cobc."""
    if tool == "cobc":
        return os.environ.get("COBC", "cobc")
    return tool


def have(command: str) -> bool:
    return shutil.which(command_for(command)) is not None


def install_hint(commands: list[str]) -> str:
    names = " and ".join(commands)
    return (f"{names} not found. Run `corn setup --system` to install what's"
            " missing with your package manager, or `corn doctor` to see it.")


def override(name: str) -> Path | None:
    """$CORN_COBPKG=/path/to/cobpkg.py runs a tool from your own checkout."""
    value = os.environ.get("CORN_" + name.upper())
    return Path(value).expanduser().resolve() if value else None


def checkout_dir(tool: Tool) -> Path:
    return home() / "tools" / f"{tool.name}-{tool.rev[:12]}"


def is_ready(tool: Tool) -> bool:
    own = override(tool.name)
    if own:
        return own.is_file()
    return (checkout_dir(tool) / ".corn-ready").is_file()


def run_quietly(cmd: list[str], cwd: Path, what: str) -> None:
    try:
        r = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
    except FileNotFoundError:
        raise CornError(install_hint([cmd[0]])) from None
    if r.returncode:
        tail = "\n".join(r.stdout.strip().splitlines()[-15:])
        raise CornError(f"{what} failed:\n{tail}")


@contextlib.contextmanager
def lock():
    """One corn at a time changes the tool directory."""
    home().mkdir(parents=True, exist_ok=True)
    with open(home() / "lock", "w") as f:
        try:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
        except ImportError:  # not a POSIX system
            pass
        yield


def fetch(tool: Tool, dest: Path) -> None:
    """Check out exactly tool.rev. Git verifies the content against it."""
    say("Fetching", f"{tool.name} {tool.rev[:12]}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{tool.name}-", dir=dest.parent))
    try:
        fmt = "sha256" if len(tool.rev) == 64 else "sha1"
        what = f"fetching {tool.name}"
        run_quietly(["git", "init", "-q", f"--object-format={fmt}", "."],
                    tmp, what)
        run_quietly(["git", "fetch", "-q", "--depth", "1",
                     f"{ORG}/{tool.name}", tool.rev], tmp, what)
        run_quietly(["git", "checkout", "-q", "--detach", tool.rev], tmp, what)
        if dest.exists():  # a build that didn't finish
            shutil.rmtree(dest)
        tmp.rename(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def ensure(name: str) -> Path:
    """The tool's entry point, fetched and built if this is its first use."""
    tool = TOOLS[name]
    missing = [c for c in tool.needs if not have(c)]
    if missing:
        raise CornError(f"{name} ({tool.about}): {install_hint(missing)}")
    for other in tool.uses:
        ensure(other)
    own = override(name)
    if own:
        if not own.is_file():
            raise CornError(f"$CORN_{name.upper()}: no such file: {own}")
        return own
    dest = checkout_dir(tool)
    if not is_ready(tool):
        with lock():
            if not is_ready(tool):  # another corn may have just done it
                fetch(tool, dest)
                if tool.build:
                    say("Building", f"{tool.name} (once)")
                    try:
                        run_quietly(list(tool.build), dest,
                                    f"building {tool.name}")
                    except CornError as e:
                        raise CornError(
                            f"{e}\nIf Rust is too old, install a current one"
                            " from https://rustup.rs and try again.") from None
                (dest / ".corn-ready").write_text(tool.rev + "\n")
    return dest / tool.entry


def tool_argv(name: str) -> list[str]:
    path = ensure(name)
    return [sys.executable, str(path)] if path.suffix == ".py" else [str(path)]


def call(name: str, args: list[str], env: dict[str, str] | None = None,
         capture: bool = False, cwd: Path | None = None):
    sys.stdout.flush()
    return subprocess.run(tool_argv(name) + args, cwd=cwd,
                          env={**os.environ, **(env or {})}, text=True,
                          capture_output=capture)


# --------------------------------------------------------------------------
# The project: a cobpkg package, or just some files
# --------------------------------------------------------------------------

CONFIG_KEYS = {"lint-skip": list, "lint-strict": bool, "cover": bool,
               "cover-min": (int, float)}


@dataclass
class Project:
    root: Path
    data: dict = field(default_factory=dict)
    package: bool = False
    _includes: list[Path] | None = None

    @property
    def config(self) -> dict:
        """The optional [corn] table in cobpkg.toml."""
        conf = self.data.get("corn", {})
        for key, value in conf.items():
            if key not in CONFIG_KEYS:
                raise CornError(f"{MANIFEST}: [corn] has no setting {key!r}"
                                f" (it has {', '.join(sorted(CONFIG_KEYS))})")
            if not isinstance(value, CONFIG_KEYS[key]) \
                    or (key == "cover-min" and isinstance(value, bool)):
                raise CornError(f"{MANIFEST}: [corn] {key}: wrong type")
        return conf

    @property
    def source_format(self) -> str:
        return self.data.get("package", {}).get("format", "fixed") \
            if self.package else "auto"

    def compiler_flags(self) -> list[str]:
        return [str(f) for f in
                self.data.get("build", {}).get("gnucobol-flags", [])]

    def includes(self) -> list[Path]:
        """Copybook directories. In a package, cobpkg resolves them."""
        if self._includes is None:
            if self.package:
                r = call("cobpkg", ["metadata"], capture=True, cwd=self.root)
                sys.stderr.write(r.stderr)
                if r.returncode:
                    raise CornError("cobpkg could not resolve the package")
                meta = json.loads(r.stdout)
                dirs = [Path(d) for d in meta["include_dirs"]]
                own = self.data.get("lib", {}).get("copy", "copy")
                dirs.append(self.root / own)
            else:
                dirs = [self.root / d for d in ("copy", "copybooks", "cpy")]
            self._includes = [d for d in dirs if d.is_dir()]
        return self._includes

    def include_flags(self) -> list[str]:
        return [a for d in self.includes() for a in ("-I", str(d))]

    def programs(self) -> list[Path]:
        """Main programs: bin/, or the [[bin]] entries."""
        listed = self.data.get("bin")
        if listed:
            return [self.root / b["path"] for b in listed]
        return sources_in(self.root / "bin")

    def suites(self) -> list[Path]:
        base = self.root / "tests" if self.package else self.root
        return walk(base, {".cut"})

    def sources(self) -> list[Path]:
        if not self.package:
            return sources_in(self.root)
        src = self.data.get("lib", {}).get("src", "src")
        return self.programs() + sources_in(self.root / src)


def walk(base: Path, suffixes: set[str]) -> list[Path]:
    out = []
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(n for n in dirs
                         if n not in IGNORED_DIRS and not n.startswith("."))
        out += [Path(d) / f for f in sorted(files)
                if Path(f).suffix.lower() in suffixes]
    return out


def sources_in(base: Path) -> list[Path]:
    return walk(base, SOURCE_SUFFIXES)


def find_project(start: Path | None = None) -> Project:
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        manifest = d / MANIFEST
        if manifest.is_file():
            try:
                data = tomllib.loads(manifest.read_text(encoding="utf-8"))
            except tomllib.TOMLDecodeError as e:
                raise CornError(f"{manifest}: {e}") from None
            return Project(d, data, package=True)
    return Project(here)


def is_free(text: str) -> bool:
    """Free format, judged the way cutlass does: a directive, or where
    IDENTIFICATION DIVISION starts."""
    if re.search(r"(?im)^\s*(>>\s*SOURCE\s+(FORMAT\s+)?(IS\s+)?FREE|"
                 r"\$SET\s+SOURCEFORMAT\W*FREE)", text):
        return True
    m = re.search(r"(?im)^([ \t]*)(IDENTIFICATION|ID)\s+DIVISION", text)
    return bool(m) and len(m.group(1).expandtabs(8)) < 7


def format_flag(path: Path, project: Project) -> str:
    fmt = project.source_format
    if fmt == "auto":
        fmt = "free" if is_free(path.read_text(errors="replace")) else "fixed"
    return "-" + fmt


def show(path: Path | str) -> str:
    """A path as the person would type it."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def pick_program(name: str | None, project: Project) -> Path:
    """A file, or the name of a program in bin/, or the only program."""
    programs = project.programs() if project.package else []
    if name:
        if Path(name).is_file():
            return Path(name).resolve()
        for p in programs:
            if p.stem.lower() == name.lower():
                return p
        raise CornError(f"no program {name!r}" + known(programs))
    if len(programs) == 1:
        return programs[0]
    raise CornError("which program?" + known(programs))


def known(programs: list[Path]) -> str:
    names = ", ".join(p.stem.lower() for p in programs)
    return f" (this package has {names})" if names else \
        " (give a .cbl file)"


def tool_env(project: Project) -> dict[str, str]:
    """Point the tools at each other's pinned copies. Only names tools that
    are ready, so nothing is fetched for a command that doesn't need it."""
    env = {}
    c2r, cut = TOOLS["cobol2rust"], TOOLS["cutlass"]
    if is_ready(c2r):
        path = override("cobol2rust") or checkout_dir(c2r) / c2r.entry
        env["COBCOV_COBOL2RUST"] = str(path)
        # cobrewind has no -I of its own, but it takes a whole command here,
        # and tells one from a plain path by its not ending in .py.
        includes = project.include_flags()
        env["COBREWIND_COBOL2RUST"] = shlex.join(
            [sys.executable, str(path), *includes]) if includes else str(path)
    if is_ready(cut):
        path = override("cutlass") or checkout_dir(cut) / cut.entry
        env["COBCOV_CUTLASS"] = str(path)
        # A package that pins its own cutlass keeps it.
        if "cutlass" not in project.data.get("test", {}):
            env["CUTLASS"] = os.environ.get("CUTLASS", str(path))
    return env


# --------------------------------------------------------------------------
# new, build, run, test and dependencies: cobpkg
# --------------------------------------------------------------------------

STARTER_PROGRAM = """\
      *> {name}: says hello. Give WS-NAME a value to greet someone.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. {prog}.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-NAME                 PIC X(30) VALUE SPACES.
       01  WS-GREETING             PIC X(40) VALUE SPACES.

       PROCEDURE DIVISION.
       MAIN-LOGIC.
           PERFORM BUILD-GREETING
           DISPLAY WS-GREETING
           STOP RUN.

       BUILD-GREETING.
           MOVE SPACES TO WS-GREETING
           IF WS-NAME = SPACES
               MOVE "Hello, world!" TO WS-GREETING
           ELSE
               STRING "Hello, " DELIMITED BY SIZE
                      WS-NAME DELIMITED BY SPACE
                      "!" DELIMITED BY SIZE
                   INTO WS-GREETING
               END-STRING
           END-IF.
"""

STARTER_SUITE = """\
       TESTSUITE "{name}"
       PROGRAM "../bin/{file}.cbl"

       TESTCASE "greets the world when no name is given"
           MOVE SPACES TO WS-NAME
           PERFORM BUILD-GREETING
           EXPECT WS-GREETING TO BE "Hello, world!"

       TESTCASE "greets a person by name"
           MOVE "Grace" TO WS-NAME
           PERFORM BUILD-GREETING
           EXPECT WS-GREETING TO BE "Hello, Grace!"
"""


def cmd_new(args: list[str]) -> int:
    """cobpkg makes the package; corn adds a program with a test, so every
    other command has something to work on from the start."""
    if "-h" in args or "--help" in args:
        return call("cobpkg", ["new", *args]).returncode
    ap = argparse.ArgumentParser(prog="corn new", add_help=False)
    ap.add_argument("path")
    ap.add_argument("--name")
    ap.add_argument("--lib", action="store_true")
    a = ap.parse_args(args)
    r = call("cobpkg", ["new", *args])
    if r.returncode or a.lib:
        return r.returncode
    root = Path(a.path)
    name = a.name or root.resolve().name
    stem = name.lower()
    (root / "bin" / f"{stem}.cbl").write_text(
        STARTER_PROGRAM.format(name=name, prog=name.upper()[:30]))
    (root / "tests" / f"{stem}.cut").write_text(
        STARTER_SUITE.format(name=name, file=stem))
    say("Next", f"cd {shlex.quote(a.path)} && corn ci")
    return 0


def cmd_cobpkg(command: str, args: list[str]) -> int:
    project = find_project()
    if command == "test":
        ensure("cutlass")
    return call("cobpkg", [command, *args],
                env=tool_env_for_cobpkg(project)).returncode


def tool_env_for_cobpkg(project: Project) -> dict[str, str]:
    # Not tool_env(): that asks cobpkg for the include directories.
    if "cutlass" in project.data.get("test", {}) \
            or not is_ready(TOOLS["cutlass"]) or "CUTLASS" in os.environ:
        return {}
    cut = TOOLS["cutlass"]
    return {"CUTLASS": str(override("cutlass")
                           or checkout_dir(cut) / cut.entry)}


def missing_file(name: str) -> CornError:
    return CornError(f"no such file: {name}")


def loose_file(args: list[str]) -> int | None:
    """Index of a .cbl file that comes before `--`, if any."""
    for i, a in enumerate(args):
        if a == "--":
            return None
        if Path(a).suffix.lower() in SOURCE_SUFFIXES:
            if not Path(a).is_file():
                raise missing_file(a)
            return i
    return None


def compile_file(source: Path, exe: Path, extra: list[str]) -> int:
    if not have("cobc"):
        raise CornError(install_hint(["cobc"]))
    project = find_project(source.parent)
    cmd = [command_for("cobc"), "-x", format_flag(source, project),
           *project.compiler_flags(), *project.include_flags(),
           "-I", str(source.parent), *extra, "-o", str(exe), str(source)]
    r = subprocess.run(cmd, stderr=subprocess.PIPE, text=True,
                       errors="replace")
    # cobc's default C flags define _FORTIFY_SOURCE twice on Debian and
    # Ubuntu, and gcc says so on every compile.
    noise = ("_FORTIFY_SOURCE", "location of the previous definition")
    sys.stderr.writelines(line for line in r.stderr.splitlines(True)
                          if not any(n in line for n in noise))
    return r.returncode


def cmd_build(args: list[str]) -> int:
    i = loose_file(args)
    if i is None:
        return cmd_cobpkg("build", args)
    source = Path(args[i])
    exe = source.with_suffix("")
    rc = compile_file(source, exe, args[:i] + args[i + 1:])
    if rc == 0:
        say("Built", show(exe))
    return 1 if rc else 0


def cmd_run(args: list[str]) -> int:
    i = loose_file(args)
    if i is None:
        return cmd_cobpkg("run", args)
    source, rest = Path(args[i]), args[i + 1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    with tempfile.TemporaryDirectory(prefix="corn-") as tmp:
        exe = Path(tmp) / source.stem
        if compile_file(source, exe, args[:i]):
            return 1
        return exit_status(subprocess.run([str(exe), *rest]).returncode)


def exit_status(rc: int) -> int:
    """A program killed by a signal exits 128+n, as in a shell."""
    return rc if rc >= 0 else 128 - rc


# --------------------------------------------------------------------------
# cover: cobcov
# --------------------------------------------------------------------------

def cmd_cover(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="corn cover", description="Run the cutlass suites (or one"
        " program) with coverage and report it. Writes lcov, Cobertura and"
        " HTML reports to target/coverage/.")
    ap.add_argument("paths", nargs="*", help=".cut suites, or a .cbl program"
                    " to run once (default: every suite)")
    ap.add_argument("--min", type=float, metavar="PCT",
                    help="fail if line coverage is lower")
    ap.add_argument("--stdin", metavar="FILE", help="input for a .cbl program")
    ap.add_argument("--add", action="store_true",
                    help="add to the last coverage instead of starting over")
    args, program_args = split_dashes(args)
    a = ap.parse_args(args)
    project = find_project()
    minimum = a.min if a.min is not None else project.config.get("cover-min")
    paths = [Path(p) for p in a.paths] or project.suites()
    for p in paths:
        if not p.is_file():
            raise missing_file(str(p))
    if not paths:
        raise CornError("no cutlass suites (tests/*.cut) to measure. Write"
                        " one, or give a program: corn cover bin/prog.cbl")

    ensure("cobcov")
    out = project.root / "target" / "coverage"
    env = {**tool_env(project), "COBCOV_DIR": str(out / "data")}
    includes = project.include_flags()
    if not a.add:
        call("cobcov", ["reset"], env, capture=True)
    failed = []
    for p in paths:
        if p.suffix.lower() == ".cut":
            r = call("cobcov", ["cutlass", str(p), *includes], env)
        else:
            stdin = ["--stdin", a.stdin] if a.stdin else []
            r = call("cobcov", ["run", *includes, *stdin, str(p), "--",
                                *program_args], env)
        if r.returncode:
            failed.append(show(p))
    if failed:
        print(f"corn: these runs failed: {', '.join(failed)}\n"
              "corn: if cobol2rust, which measures coverage, can't compile a"
              " program cobc can, `cover = false` under [corn] in"
              f" {MANIFEST} leaves coverage out of corn ci",
              file=sys.stderr)
    if not any((out / "data").glob("*.cov.json")):
        print("corn: nothing was recorded, so there is no coverage to"
              " report", file=sys.stderr)
        return 1
    limit = ["--fail-under", str(minimum)] if minimum is not None else []
    print()
    r = call("cobcov", [
        "report", "--base", str(project.root), "--github-summary",
        "-f", "text", "-f", "lcov", "-o", str(out / "lcov.info"),
        "-f", "cobertura", "-o", str(out / "cobertura.xml"),
        "-f", "html", "-o", str(out / "index.html"), *limit], env)
    if r.returncode == 0 or (limit and r.returncode == 2):
        say("Wrote", f"{show(out)}/index.html, lcov.info, cobertura.xml")
    return 1 if failed or r.returncode else 0


def split_dashes(args: list[str]) -> tuple[list[str], list[str]]:
    if "--" in args:
        i = args.index("--")
        return args[:i], args[i + 1:]
    return args, []


# --------------------------------------------------------------------------
# lint: cobc, cobredef and cobprune, as one list
# --------------------------------------------------------------------------

LINTERS = ("cobc", "cobredef", "cobprune")
SEVERITIES = ("error", "warning", "note")


@dataclass
class Finding:
    file: str
    line: int
    column: int
    severity: str
    message: str
    tool: str
    code: str

    def text(self) -> str:
        where = f"{self.file}:{self.line}" + \
            (f":{self.column}" if self.column else "")
        return (f"{where}: {self.severity}: {self.message}"
                f" [{self.tool}/{self.code}]")

    def github(self) -> str:
        """A workflow command: GitHub shows it on the line in the PR."""
        kind = "notice" if self.severity == "note" else self.severity
        props = {"file": self.file, "line": self.line or 1,
                 "title": f"{self.tool}/{self.code}"}
        if self.column:
            props["col"] = self.column

        def esc(v, extra=()):
            s = str(v).replace("%", "%25").replace("\r", "%0D") \
                .replace("\n", "%0A")
            for c in extra:
                s = s.replace(c, f"%{ord(c):02X}")
            return s
        joined = ",".join(f"{k}={esc(v, ':,')}" for k, v in props.items())
        return f"::{kind} {joined}::{esc(self.message)}"


@dataclass
class Skip:
    """A check that couldn't look at a file. Reported, never silent."""
    file: str
    tool: str
    why: str


COBC_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+): (?P<sev>error|warning|note): "
    r"(?P<msg>.*?)(?: \[-W(?:error=)?(?P<code>[\w-]+)\])?$")
COBREDEF_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):(?P<col>\d+): "
    r"(?P<sev>error|warning|note): (?P<msg>.*) \[(?P<code>[\w-]+)\]$")


def lint_cobc(path: Path, project: Project):
    cmd = [command_for("cobc"), "-fsyntax-only", "-Wall",
           format_flag(path, project), *project.compiler_flags(),
           *project.include_flags(), "-I", str(path.parent), str(path)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                       env={**os.environ, "LC_ALL": "C"})
    found = []
    for line in r.stderr.splitlines():
        m = COBC_LINE.match(line)
        if m:
            found.append(Finding(show(m["file"]), int(m["line"]), 0, m["sev"],
                                 m["msg"], "cobc", m["code"] or "syntax"))
    if r.returncode and not any(f.severity == "error" for f in found):
        found.append(Finding(show(path), 0, 0, "error",
                             r.stderr.strip() or "cobc failed", "cobc",
                             "failed"))
    return found, []


def lint_cobredef(path: Path, project: Project):
    r = call("cobredef", ["-I", str(path.parent), *project.include_flags(),
                          str(path)], capture=True)
    found = []
    for line in r.stdout.splitlines():
        m = COBREDEF_LINE.match(line)
        if m:
            found.append(Finding(show(m["file"]), int(m["line"]),
                                 int(m["col"]), m["sev"], m["msg"],
                                 "cobredef", m["code"]))
    if r.returncode not in (0, 1) or (r.returncode and not found):
        return found, [Skip(show(path), "cobredef", first_line(r.stderr))]
    return found, []


def lint_cobprune(path: Path, project: Project):
    r = call("cobprune", [str(path), "--json"], capture=True)
    try:
        report = json.loads(r.stdout) if r.returncode == 0 else None
    except json.JSONDecodeError:
        report = None
    if report is None:
        return [], [Skip(show(path), "cobprune", first_line(r.stderr))]
    if any("COPY/REPLACE" in n for n in report["notes"]):
        # It can't see uses inside copybooks, so "unused" would be a guess.
        return [], [Skip(show(path), "cobprune",
                         "the program uses COPY or REPLACE")]
    return [Finding(show(path), f["line"], 0, unused_severity(f),
                    f"{f['name']} is never used ({f['why']})",
                    "cobprune", "unused")
            for f in report["findings"]
            if f["status"] == "unused" and f["action"] != "keep"], []


def unused_severity(finding: dict) -> str:
    """Storage nothing uses is a warning. An unused field inside a record, or
    an unused condition name, often documents a layout: a note."""
    return "warning" if finding["level"] in (1, 77, 78) else "note"


def first_line(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[0] if lines else "it failed without saying why"


def lint(paths: list[Path], project: Project, skip: set[str]):
    findings: list[Finding] = []
    skips: list[Skip] = []
    checks = {"cobc": lint_cobc, "cobredef": lint_cobredef,
              "cobprune": lint_cobprune}
    for path in paths:
        for tool, check in checks.items():
            if tool in skip:
                continue
            found, skipped = check(path, project)
            findings += found
            skips += skipped
            if any(f.severity == "error" for f in found) and tool == "cobc":
                break  # it doesn't compile; the others would only echo that
    findings = [f for f in unique(findings) if f.code not in skip
                and f"{f.tool}/{f.code}" not in skip]
    findings.sort(key=lambda f: (f.file, f.line, f.column, f.tool))
    return findings, skips


def unique(findings: list[Finding]) -> list[Finding]:
    """A copybook's finding shows up once, not once per program."""
    seen, out = set(), []
    for f in findings:
        key = f.text()
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def cmd_lint(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="corn lint", description="Compiler warnings (cobc -Wall),"
        " numbers read through the wrong view (cobredef) and data nothing"
        " uses (cobprune), as one list.")
    ap.add_argument("paths", nargs="*", help="files or directories (default:"
                    " the package's bin/ and src/, or every program here)")
    ap.add_argument("--strict", action="store_true", help="warnings fail too")
    ap.add_argument("--skip", action="append", default=[], metavar="CHECK",
                    help="leave out a tool (cobprune) or one check"
                    " (cobc/unfinished); repeatable")
    ap.add_argument("--format", choices=("text", "json", "github"),
                    default="github" if os.environ.get("GITHUB_ACTIONS")
                    == "true" else "text")
    a = ap.parse_args(args)
    project = find_project()
    paths: list[Path] = []
    for p in map(Path, a.paths):
        if p.is_dir():
            paths += sources_in(p)
        elif p.is_file():
            paths.append(p)
        else:
            raise missing_file(str(p))
    paths = paths or ([] if a.paths else project.sources())
    if not paths:
        raise CornError("no COBOL programs (.cbl, .cob) to lint")
    skip = set(a.skip) | set(project.config.get("lint-skip", []))
    strict = a.strict or project.config.get("lint-strict", False)
    if "cobc" not in skip and not have("cobc"):
        raise CornError(install_hint(["cobc"]))
    for name in ("cobredef", "cobprune"):
        if name not in skip:
            ensure(name)

    findings, skips = lint(paths, project, skip)
    counts = {s: sum(f.severity == s for f in findings) for s in SEVERITIES}
    if a.format == "json":
        print(json.dumps({"findings": [asdict(f) for f in findings],
                          "skipped": [asdict(s) for s in skips],
                          "files": len(paths), "counts": counts}, indent=2))
    else:
        for f in findings:
            print(f.github() if a.format == "github" else f.text())
        for s in skips:
            print(f"{s.file}: not checked by {s.tool}: {s.why}")
        print(f"{plural(len(paths), 'file')}: "
              + ", ".join(plural(n, s) for s, n in counts.items()))
    return 1 if counts["error"] or (strict and counts["warning"]) else 0


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


# --------------------------------------------------------------------------
# debug: cobrewind
# --------------------------------------------------------------------------

def recording(program: Path, project: Project) -> tuple[Path, Path]:
    out = project.root / "target" / "debug"
    return out, out / (program.stem + ".trace")


def record(program: Path, project: Project, stdin: str | None,
           program_args: list[str]) -> Path:
    out, trace = recording(program, project)
    out.mkdir(parents=True, exist_ok=True)
    trace.unlink(missing_ok=True)  # never answer from an older run
    args = ["record", str(program), "-o", str(out)]
    if stdin:
        args += ["--stdin", stdin]
    call("cobrewind", [*args, "--", *program_args], tool_env(project))
    if not trace.is_file():  # its exit status is the program's own
        raise CornError(f"{show(program)} could not be recorded")
    return trace


def is_fresh(trace: Path, program: Path, project: Project) -> bool:
    """Is the recording newer than the program and every copybook?"""
    if not trace.is_file():
        return False
    inputs = [program] + [Path(d) / f for base in project.includes()
                          for d, _, files in os.walk(base, followlinks=True)
                          for f in files]
    newest = max(p.stat().st_mtime for p in inputs if p.exists())
    return trace.stat().st_mtime >= newest


def cmd_debug(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="corn debug", description="Run a program once, then step through"
        " that run forwards and backwards. Type `help` inside. Arguments"
        " after -- go to the program.")
    ap.add_argument("program", nargs="?", help="a .cbl file, or a name in"
                    " bin/ (default: the only program)")
    ap.add_argument("--stdin", metavar="FILE", help="what the program reads")
    ap.add_argument("--record-only", action="store_true",
                    help="record the run and stop; ask with corn who")
    args, program_args = split_dashes(args)
    a = ap.parse_args(args)
    project = find_project()
    program = pick_program(a.program, project)
    ensure("cobrewind")
    trace = record(program, project, a.stdin, program_args)
    if a.record_only:
        return 0
    return call("cobrewind", ["repl", str(trace)],
                tool_env(project)).returncode


def cmd_ask(command: str, args: list[str]) -> int:
    what = {"who": "Who changed a field, and from what, newest first.",
            "bytes": "A record's storage, byte by byte."}[command]
    ap = argparse.ArgumentParser(
        prog=f"corn {command}", description=what + " Uses the last recording,"
        " or records the program now if there is none or it's out of date.")
    ap.add_argument("program", help="a .cbl file, or a name in bin/")
    ap.add_argument("field", help='a data name, e.g. WS-TOTAL, "WS-ID OF'
                    ' WS-ACCOUNT" or "WS-AMT(4)"')
    ap.add_argument("--at", metavar="STEP", help="as of this step")
    ap.add_argument("--stdin", metavar="FILE",
                    help="what the program reads, if it has to be recorded")
    if command == "who":
        ap.add_argument("--all", action="store_true", help="every change")
    a = ap.parse_args(args)
    project = find_project()
    program = pick_program(a.program, project)
    ensure("cobrewind")
    _, trace = recording(program, project)
    if a.stdin or not is_fresh(trace, program, project):
        record(program, project, a.stdin, [])
    extra = (["--at", a.at] if a.at else []) + \
        (["--all"] if getattr(a, "all", False) else [])
    return call("cobrewind", [command, str(trace), a.field, *extra],
                tool_env(project)).returncode


# --------------------------------------------------------------------------
# Everything else
# --------------------------------------------------------------------------

def cmd_layout(args: list[str]) -> int:
    return call("cobls", ["layout", *args]).returncode


def cmd_prune(args: list[str]) -> int:
    return call("cobprune", args).returncode


def cmd_ci(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="corn ci", description="Everything a pull request should pass:"
        " lint, build and test, coverage. Runs them all, then says which"
        " failed.")
    ap.add_argument("--min", type=float, metavar="PCT",
                    help="fail if line coverage is lower")
    ap.add_argument("--strict", action="store_true",
                    help="lint warnings fail too")
    a = ap.parse_args(args)
    project = find_project()
    if not project.package:
        raise CornError(f"corn ci needs a package ({MANIFEST}). Make one with"
                        " corn new, or corn init in this directory.")
    steps = [("lint", lambda: cmd_lint(["--strict"] if a.strict else [])),
             ("test", lambda: cmd_cobpkg("test", [
                 "--junit", str(project.root / "target/junit.xml")]))]
    why_no_cover = "no cutlass suites in tests/" if not project.suites() \
        else "" if project.config.get("cover", True) \
        else f"cover = false in {MANIFEST}"
    if not why_no_cover:
        minimum = ["--min", str(a.min)] if a.min is not None else []
        steps.append(("cover", lambda: cmd_cover(minimum)))
    results = []
    for name, step in steps:
        print(f"==> corn {name}", flush=True)
        try:
            ok = step() == 0
        except CornError as e:
            print(f"corn: {e}", file=sys.stderr)
            ok = False
        results.append((name, ok))
        print(flush=True)
    for name, ok in results:
        print(f"  {'ok  ' if ok else 'FAIL'}  {name}")
    if why_no_cover:
        print(f"  --    cover, not run: {why_no_cover}")
    return 0 if all(ok for _, ok in results) else 1


def cmd_tool(args: list[str]) -> int:
    if not args or args[0] in ("-h", "--help"):
        print("usage: corn tool NAME [ARGS...]\n\nRun one of the tools"
              " directly, with the others set up for it:\n")
        for t in TOOLS.values():
            print(f"  {t.name:<11} {t.about}")
        return 0 if args else 2
    if args[0] not in TOOLS:
        raise CornError(f"no tool {args[0]!r}. corn has: {', '.join(TOOLS)}")
    name = args[0]
    ensure(name)
    project = find_project()
    env = tool_env_for_cobpkg(project) if name == "cobpkg" \
        else tool_env(project)
    return exit_status(call(name, args[1:], env).returncode)


def cmd_setup(args: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="corn setup", description="Fetch and build every tool now,"
        " instead of on first use. Afterwards corn needs no network, except"
        " for dependencies.")
    ap.add_argument("--system", action="store_true",
                    help="first install GnuCOBOL, git and Rust with apt, dnf"
                    " or brew (may ask for your password)")
    a = ap.parse_args(args)
    if a.system:
        install_system_packages()
    failed: list[str] = []
    for name, tool in TOOLS.items():
        if set(tool.uses) & set(failed):  # said why already
            failed.append(name)
            continue
        try:
            ensure(name)
        except CornError as e:
            print(f"corn: {e}", file=sys.stderr)
            failed.append(name)
    if failed:
        print(f"corn: not ready: {', '.join(failed)}", file=sys.stderr)
        return 1
    say("Ready", f"{len(TOOLS)} tools in {home()}")
    return 0


def install_system_packages() -> None:
    needed = {c for t in TOOLS.values() for c in t.needs} | {"git"}
    if all(map(have, needed)):
        say("System", "GnuCOBOL, git and Rust are already installed")
        return
    for manager, packages in SYSTEM_PACKAGES.items():
        if not shutil.which(manager):
            continue
        sudo = ["sudo"] if manager != "brew" and hasattr(os, "geteuid") \
            and os.geteuid() != 0 else []
        cmds = [[*sudo, manager, "install",
                 *([] if manager == "brew" else ["-y"]), *packages]]
        if manager == "apt-get":
            cmds.insert(0, [*sudo, "apt-get", "update"])
        for cmd in cmds:
            say("Running", shlex.join(cmd))
            if subprocess.run(cmd).returncode:
                raise CornError(f"{shlex.join(cmd)} failed")
        return
    raise CornError("no apt, dnf or brew here. Install GnuCOBOL 3"
                    " (https://gnucobol.sourceforge.io), git and Rust"
                    " (https://rustup.rs), then run corn setup again.")


def version_of(command: str) -> str:
    try:
        r = subprocess.run([command_for(command), "--version"],
                           capture_output=True, text=True)
    except OSError:
        return ""
    return first_line(r.stdout) if r.returncode == 0 else ""


def cmd_doctor(args: list[str]) -> int:
    argparse.ArgumentParser(
        prog="corn doctor", description="What is installed, what isn't, and"
        " what that stops you doing. Changes nothing.").parse_args(args)
    ok = True
    print(f"corn {__version__}, Python {sys.version.split()[0]}\n")
    print("On this computer:")
    wants = {"cobc": "everything", "git": "fetching the tools",
             "rustc": "coverage, debugging",
             "cargo": "coverage, debugging, lint, layout"}
    for command, why in wants.items():
        if have(command):
            print(f"  ok       {command:<11} {version_of(command)}")
        else:
            ok = False
            print(f"  missing  {command:<11} needed for {why}")
    print(f"\nTools, in {home() / 'tools'}:")
    for t in TOOLS.values():
        own = override(t.name)
        if own:
            state = "yours" if own.is_file() else "missing"
            ok = ok and own.is_file()
            print(f"  {state:<8} {t.name:<11} {own}")
        else:
            state = "ok" if is_ready(t) else "on use"
            print(f"  {state:<8} {t.name:<11} {t.rev[:12]}  {t.about}")
    print("\n" + ("Ready." if ok else
                  "Run `corn setup --system` to install what's missing."))
    return 0 if ok else 1


COMMANDS = {
    "new": (cmd_new, "start a package, with a program and a test"),
    "init": (None, "make this directory a package"),
    "build": (cmd_build, "compile the package, or one .cbl file"),
    "run": (cmd_run, "build and run it"),
    "test": (None, "run the tests: programs and cutlass suites"),
    "cover": (cmd_cover, "run the suites with coverage, and report it"),
    "lint": (cmd_lint, "warnings, bad REDEFINES and unused data"),
    "ci": (cmd_ci, "lint, test and cover: what a pull request should pass"),
    "debug": (cmd_debug, "step through a run, forwards and backwards"),
    "who": (lambda a: cmd_ask("who", a), "who last changed a field"),
    "bytes": (lambda a: cmd_ask("bytes", a), "a record's bytes after a run"),
    "layout": (cmd_layout, "where every field sits in its record"),
    "prune": (cmd_prune, "take out unused data, moving no bytes"),
    "add": (None, "add a dependency"),
    "remove": (None, "remove one"),
    "update": (None, "move dependencies to newer versions"),
    "fetch": (None, "resolve, lock and download dependencies"),
    "tree": (None, "show the dependency tree"),
    "clean": (None, "remove target/ and .cobpkg/"),
    "setup": (cmd_setup, "fetch every tool now"),
    "doctor": (cmd_doctor, "what is installed and what isn't"),
    "tool": (cmd_tool, "run one of the tools directly"),
}

GROUPS = (
    ("Build", ("new", "init", "build", "run")),
    ("Check", ("test", "cover", "lint", "ci")),
    ("Look inside", ("debug", "who", "bytes", "layout", "prune")),
    ("Dependencies", ("add", "remove", "update", "fetch", "tree")),
    ("corn itself", ("setup", "doctor", "tool", "clean")),
)


def usage() -> str:
    out = ["corn: the one COBOL command\n", "usage: corn COMMAND [ARGS...]"]
    for title, names in GROUPS:
        out.append(f"\n{title}:")
        out += [f"  {n:<8} {COMMANDS[n][1]}" for n in names]
    out.append("\ncorn COMMAND --help says more. "
               "https://cobolverse.github.io/corn/")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(usage())
        return 0 if argv else 2
    if argv[0] in ("-V", "--version", "version"):
        print(f"corn {__version__}")
        return 0
    name, args = argv[0], argv[1:]
    if name not in COMMANDS:
        import difflib
        near = difflib.get_close_matches(name, COMMANDS, 1)
        hint = f" Did you mean {near[0]}?" if near else ""
        print(f"corn: no command {name!r}.{hint} (corn help)",
              file=sys.stderr)
        return 2
    fn = COMMANDS[name][0]
    try:
        return fn(args) if fn else cmd_cobpkg(name, args)
    except CornError as e:
        print(f"corn: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
