---
name: spec-writing
description: Turn a feature request into a spec in specs/proposed/ (SPEC, DESIGN, TEST-CASES, IMPLEMENTATION) that a person can approve and another agent can build. Use before any behaviour change.
---
<!-- Generated from .agents/skills/spec-writing/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Spec writing

## Purpose

Separate deciding what to build from building it, so the person approves the
what, and the builder (any model) can't misunderstand it.

## Procedure

1. Read the request, `project.yaml` (components, interfaces, constraints),
   `docs/ARCHITECTURE.md`, and existing specs that touch the same interface.
2. Copy `specs/_template/` to `specs/proposed/<id>/` (`id` lowercase-dashed).
3. `SPEC.md`: the problem in one paragraph; behaviour precise enough that two
   people would build the same thing (inputs, outputs, every error); which
   `stable` interfaces change (that's breaking: say so); non-goals.
4. `DESIGN.md`: components touched; any new dependency (and the exact
   `project.yaml` change it needs); the interface (show the command line and its output);
   alternatives rejected and why.
5. `TEST-CASES.md`: one `TC-AREA-nnn` per behaviour and per error, boundaries
   on both sides, plus properties.
6. Leave `IMPLEMENTATION.md` as the template says. `status: proposed`,
   `approved_by: ""`.
7. `make check-specs`.
8. Open a PR titled `docs(spec): <id>` and list open questions for the person.

## Output

The spec PR, and the open questions.

## Restrictions

Don't write code or tests. Don't mark it approved. If the request conflicts
with a constraint in `project.yaml`, say so rather than designing around it.
