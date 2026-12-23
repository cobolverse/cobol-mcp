---
name: refactoring
description: Change the structure of the server without changing behaviour, proven by unchanged tests. Use for renames, splitting functions, simplifying conditions.
---
<!-- Generated from .agents/skills/refactoring/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Refactoring

## Purpose

Better structure, identical behaviour, and proof of both.

## Procedure

1. `make validate` and `make e2e` on the starting point: both pass.
2. Make one structural change at a time. **Don't touch tests** in the same
   commit: the tests are the proof, and changing them breaks the proof.
3. After each step: `make test`.
4. `cobol_mcp/` imports only the standard library, and `corn.py` stays unchanged.
5. At the end: `make validate`, `make e2e`, `make docs`.

## Output

A PR titled `refactor(...)`, with no test changes and a one-line reason.

## Restrictions

No behaviour change, however small; that's a separate PR with a spec or a bug.
Tool names, argument names and result fields are behaviour: clients read them.
