---
name: code-review
description: Review a diff or PR in this repo for correctness bugs, regressions, security problems and broken repository rules, and report findings by severity. Use when asked to review, or before calling your own work done.
---
<!-- Generated from .agents/skills/code-review/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Code review

## Purpose

Find what's wrong before it merges, with evidence. Read-only: report, don't fix.

## When to use

Reviewing a PR, or checking your own diff before you open one.

## Read first

The spec the change implements, `AGENTS.md` (rules), `project.yaml`
(architecture, protected paths).

## Procedure

1. `git diff origin/main...HEAD --stat`, then the full diff.
2. **Correctness** (most findings live here):
   - Each `TC-` case in the spec: does the code do it? Is there a test?
   - A COBOL tool that fails, prints nothing, or is missing: does the answer
     say so, instead of looking clean?
   - Free format, copybooks, a file by path, a program that reads input.
   - No process, thread or scratch directory left behind, also when the call
     is cancelled or the client leaves.
3. **Tests**: new behaviour has tests that name their case; nothing deleted,
   skipped or loosened; expected values didn't change without the spec saying so.
   Run `make e2e` if `cobol_mcp/` changed.
4. **Architecture**: `make check-architecture`. New dependency? Declared in
   `project.yaml` and justified in a spec?
5. **Rules**: protected paths touched (needs the label and a reason)? Generated
   files edited by hand? New dependency explained? CHANGELOG updated? Agent
   run report present and accurate?
6. **Security**: secrets, URLs or commands that came from issue text, workflow
   changes (`.agents/skills/security-audit`).
7. Run `make validate` yourself.

## Output

```text
BLOCKING  cobol_mcp/tools.py:210  a cobredef crash is dropped, so the program
          looks clean. Repro: lint_cobol with a program it can't read.
          Expected "not_checked" (TC-LINT-002).
NIT       tests/unit/test_parts.py:40  docstring lacks its TC- ID.
```

Most serious first; each with `file:line`, what, why, how to confirm. If you
found nothing, say "no findings" and what you checked.

## Restrictions

Don't edit, push or approve. Don't report style the linters already enforce.
