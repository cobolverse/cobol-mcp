# SPDX-License-Identifier: MIT
"""cobol-mcp: serve the tools, or get them ready."""

from __future__ import annotations

import argparse
import contextlib
import io
import sys
from pathlib import Path

from . import __version__, corn, server
from .workspace import Opener


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="cobol-mcp", description="COBOL tools for AI models, as an MCP"
        " server on stdin and stdout. https://cobolverse.github.io/cobol-mcp/")
    ap.add_argument("--version", action="version",
                    version=f"cobol-mcp {__version__}")
    ap.add_argument("--root", action="append", type=Path, metavar="DIR",
                    help="a directory whose COBOL files the tools may read"
                    " by path; repeatable (default: the current directory)")
    sub = ap.add_subparsers(dest="command")
    setup = sub.add_parser("setup", help="fetch and build every tool now,"
                           " instead of on first use")
    setup.add_argument("--system", action="store_true", help="first install"
                       " GnuCOBOL, git and Rust with apt, dnf or brew")
    sub.add_parser("doctor", help="what is installed and what isn't")
    a = ap.parse_args(argv)
    try:
        if a.command == "setup":
            return corn.cmd_setup(["--system"] if a.system else [])
        if a.command == "doctor":
            text = io.StringIO()
            with contextlib.redirect_stdout(text):
                status = corn.cmd_doctor([])
            print(text.getvalue().replace("corn setup", "cobol-mcp setup"),
                  end="")
            return status
        roots = a.root or [Path.cwd()]
        for r in roots:
            if not r.is_dir():
                ap.error(f"--root {r}: no such directory")
        server.serve(Opener(roots))
    except corn.CornError as e:
        print(f"cobol-mcp: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
