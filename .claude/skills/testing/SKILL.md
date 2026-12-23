---
name: testing
description: Write tests for the server that prove a spec and fail when the code is wrong - unit tests without COBOL, end-to-end tests with the real tools. Use when adding a feature, fixing a bug, or updating corn.py.
---
<!-- Generated from .agents/skills/testing/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Testing

## Purpose

Tests here have one job: fail when the code is wrong.

## Read first

- The spec's `TEST-CASES.md` and `SPEC.md`, and `docs/TESTING.md`.
- `tests/unit/test_protocol.py`: `talk()` runs a conversation with the server.
- `tests/e2e/client.py`: a client that starts the real server.

## Procedure

1. **One test per spec case**, with the ID at the start of the docstring
   (`"""TC-MCP-007 ..."""`). `make check-specs` lists cases without one.
2. **Unit or end to end?** What the server does with an answer is a unit
   test. What a COBOL tool really answers is an end-to-end test. A new assumption
   about a tool needs both.
3. **Assert exact values**: the line, the message, the field, not "there was an
   error".
4. **Stage the failure too**: the tool crashes, prints nothing, or is missing.
5. **Watch it fail**: run it before the code exists, or break the line and
   run it again.
6. `make test`, `make e2e`, `make validate`.

## Output

Tests that fail on the bug or the missing feature and pass after it.

## Restrictions

- Never delete, skip or weaken a test to make the suite pass.
- Never change an expected value to match the code unless the spec says the
  old value was wrong; say so in the PR.
- Unit tests never use the network.
