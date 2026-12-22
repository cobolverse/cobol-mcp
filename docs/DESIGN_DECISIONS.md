# Design decisions

Short architecture decision records. Newest last; never rewrite an accepted
one, supersede it. The repository's own rules (make as the only interface,
facts in `project.yaml`, one source for agent roles) are
[cob_template's](https://github.com/cobolverse/cob_template/blob/main/docs/DESIGN_DECISIONS.md)
and apply here too.

## ADR-001: Tools for questions, not one tool per program

**Status:** accepted, 2026-12-22

The cobolverse has over a dozen tools, each with its own options. A model picks
badly among many similar tools, and every description costs context. So there
are nine, named after what somebody wants to know, and each uses whichever
programs answer it.

## ADR-002: Python, standard library only

**Status:** accepted, 2026-12-22

Most of the tools being driven are Python. Without dependencies, a client can
start the server with any Python 3.11. MCP's stdio transport is JSON lines, and
the tests check our side with the official SDK's behaviour in both eras.
couple-relay already is the MCP server written in COBOL.

## ADR-003: Speak both protocol eras

**Status:** accepted, 2026-12-22

The 2026-07-28 revision dropped the `initialize` handshake, and most clients
still use it. The server decides request by request: with the new `_meta` it
answers the new way, otherwise the old way. It keeps no session state, so
nothing can get confused.

## ADR-004: Copy corn.py

**Status:** accepted, 2026-12-22

corn already decides which commit of each tool works with the others, and how
to fetch and build them. A copy keeps one list for both, and keeps the server
installable alone. It is never edited here. Alternatives: a dependency (corn
isn't a package), or a second list (it would drift).

## ADR-005: A container for untrusted programs, limits for the rest

**Status:** accepted, 2026-12-22

COBOL can open files and `CALL "SYSTEM"`. A sandbox of our own would work on one
kind of Linux and be trusted on all of them. The container with
`--network none` is a boundary people already know. On the host, the server
limits accidents and says plainly that it isn't a sandbox.
