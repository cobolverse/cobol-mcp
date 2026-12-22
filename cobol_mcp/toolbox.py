# SPDX-License-Identifier: MIT
"""The cobolverse tools, as corn fetches and pins them.

corn.py is corn (https://github.com/cobolverse/corn), copied in unchanged:
which tools exist, at which commits, and how to get them is decided there and
nowhere else. This module is the server's side of that border.
"""

from __future__ import annotations

import contextlib
import os
import sys
import threading
from pathlib import Path

from . import corn, runner
from .workspace import ToolError

_current = threading.local()


def _say(verb: str, text: str) -> None:
    """corn announces downloads and builds; pass them on to the client."""
    ctx = getattr(_current, "ctx", None)
    if ctx:
        ctx.progress(f"{verb} {text}")
    print(f"cobol-mcp: {verb} {text}", file=sys.stderr, flush=True)


corn.say = _say


@contextlib.contextmanager
def reporting_to(ctx: runner.Context):
    _current.ctx = ctx
    try:
        yield
    except corn.CornError as e:
        hint = str(e).replace("Run `corn setup --system`",
                              "Run `cobol-mcp setup --system`")
        raise ToolError(hint.replace("`corn doctor`", "`cobol-mcp doctor`")) \
            from None
    finally:
        _current.ctx = None


def ensure(name: str) -> Path:
    return corn.ensure(name)


def argv(name: str) -> list[str]:
    return corn.tool_argv(name)


def cobfront() -> str:
    """cobol2rust's build makes the parser both of them use."""
    path = ensure("cobol2rust").parent / \
        "build/cobfront/target/release/cobfront"
    if not path.is_file():
        raise ToolError(f"cobfront is missing from {path.parent}. Delete"
                        " that cobol2rust directory and try again.")
    return str(path)


def env() -> dict[str, str]:
    """For the tools themselves: where to find each other's pinned copies."""
    return {**os.environ, **corn.tool_env(corn.Project(Path("/nonexistent"))),
            "LC_ALL": "C", "NO_COLOR": "1"}


def run(name: str, args: list[str], *, timeout: float,
        ctx: runner.Context, cwd=None,
        extra: dict | None = None) -> runner.Result:
    r = runner.run([*argv(name), *args], cwd=cwd, env={**env(), **(extra or {})},
                   timeout=timeout, ctx=ctx, limit=20_000_000)
    if r.timed_out:
        raise ToolError(f"{name} did not finish in {timeout:g} seconds")
    return r
