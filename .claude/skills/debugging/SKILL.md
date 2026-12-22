---
name: debugging
description: Find the cause of a bug in the server, reproduce it as a failing test, fix it, and prove the fix. Use for wrong output, a failing test, a COBOL tool that breaks under the server, or a bug report.
---
<!-- Generated from .agents/skills/debugging/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Debugging

## Purpose

Turn a symptom into a failing test, then a fix that the test proves.

## Read first

- `specs/implemented/cobol-mcp/SPEC.md`: what *should* happen.
- `docs/ARCHITECTURE.md`: how the server finds and calls the tools.

## Procedure

1. **Reproduce** with the smallest program and `cobol-mcp doctor`'s output.
2. **Whose bug is it?** Run the COBOL tool without the server, the same way: the
   entry points are under `~/.corn/tools/`. If the tool is wrong on its own,
   open an issue in its repository with the program, what happened and what
   `cobc` does. The server may then only explain it better.
3. **Decide what's right** from the spec. If it's silent, ask the person.
4. **Write the failing test first** with the spec case ID (add a `TC-` row to
   `TEST-CASES.md` if it's an unlisted case), and watch it fail for the
   reason you expect.
5. **Fix the cause.** Usual suspects: a message format a compiler changed
   (`compilers.parse`), copybook directories (`Workspace.include_flags`), an
   exit status read as the wrong thing, a path that wasn't turned back into
   the caller's (`Workspace.relabel`).
6. `make validate`, `make e2e`.

## Output

A PR with the failing-then-passing test, the fix, the cause in one sentence
in the PR description, and a `CHANGELOG.md` "Fixed" line.

## Restrictions

- No fix without a test that failed before it.
- Don't change expected values in existing tests to fit the bug.
- If the "bug" is the spec being wrong, that's a spec change: ask first.
