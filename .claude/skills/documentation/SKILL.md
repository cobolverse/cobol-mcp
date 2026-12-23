---
name: documentation
description: Keep this repo's docs true - README, docs/, specs, CHANGELOG, AGENTS.md - after a change, or audit them against the code. Use when code changes make docs wrong or when asked to document something.
---
<!-- Generated from .agents/skills/documentation/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Documentation

## Purpose

Docs that are true today. A wrong doc is worse than none, because agents
believe it.

## Procedure

1. List what the change affects: commands (`Makefile`, `project.yaml`
   commands), paths, interfaces, behaviour, thresholds.
2. `grep -rn` each changed name across `*.md`, `project.yaml`, `.github/`.
3. Update each mention. Facts with a source of truth (`project.yaml`) point
   at it instead of repeating it where possible.
4. Numbers come from a run: give the command (`make e2e` printed 11/21).
5. Generated docs (`docs/architecture.mmd`): `make docs`, never by hand.
6. `CHANGELOG.md`: a line under Unreleased in the right section (Added,
   Changed, Fixed, Removed, Security).
7. `make validate` (markdownlint runs in pre-commit: `pre-commit run --all-files`).

## Output

Doc changes in the same PR as the code change, or a `docs:` PR listing each
statement corrected and the evidence.

## Restrictions

Don't document plans as facts. Don't edit protected docs (`SECURITY.md`,
`STANDARD.md`'s rules) without the person asking.
