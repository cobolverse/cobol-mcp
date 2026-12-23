# The cobolverse AI Repository Standard (CARS) v1

A small, language-independent standard for every cobolverse repository, so
that an agent opening a COBOL compiler, a Rust tool or a Python script finds
the same things in the same places. Each repository **extends** it for its
language; none removes a rule.

"MUST" rules are checked by `make check-standard` (`tools/check_standard.py`,
from `standard.yaml`) or by CI, as noted. "SHOULD" rules are reviewed.

## Principles

1. **Machine-readable project knowledge.** Facts are data, checked against the code.
2. **Standard agent instructions and capabilities.** AGENTS.md, skills, roles.
3. **Reproducible environments.** A devcontainer, pinned tools, one command to set up.
4. **Automated quality enforcement.** Tools say no; documents explain why.
5. **Explicit security boundaries.** Enforced by permissions, not by instructions.
6. **Continuous verification of agent changes.** CI proves; reports record; evals measure.

## K: Knowledge

- **CARS-K1** MUST: `project.yaml` at the root, valid against its schema, declaring
  `standard: cars/1`, the components with their paths and allowed dependencies,
  the constraints, the commands, quality thresholds, protected and generated paths.
- **CARS-K2** MUST: every command in `project.yaml` is a make target.
- **CARS-K3** MUST: CI checks the code against the declared architecture
  (here `make check-architecture`).
- **CARS-K4** SHOULD: public interfaces are listed in `project.yaml: interfaces`
  with a spec and a stability level.

## A: Agent instructions and capabilities

- **CARS-A1** MUST: `AGENTS.md` with the sections Commands, Where things live,
  Coding standards, Boundaries, When you finish. `CLAUDE.md` and
  `.github/copilot-instructions.md` point at it rather than repeat it.
- **CARS-A2** MUST: skills in `.agents/skills/<name>/SKILL.md` (Agent Skills
  format: `name`, `description`; sections Purpose, Procedure, Output,
  Restrictions), at least code-review, testing, debugging, documentation.
- **CARS-A3** MUST: agent roles in `.github/agents/<role>.agent.md`, at least
  architect, developer and reviewer, each declaring its tools; the reviewer
  can't edit.
- **CARS-A4** MUST: copies for other tools (`.claude/`) are generated from those
  sources and checked for staleness.

## D: Documentation

- **CARS-D1** MUST: README, CONTRIBUTING, LICENSE, SECURITY, CHANGELOG (Keep a
  Changelog), `docs/` PRODUCT, ARCHITECTURE, DESIGN_DECISIONS, DEVELOPMENT,
  TESTING, GLOSSARY, and `specs/README.md`.
- **CARS-D2** SHOULD: behaviour changes start as a spec in `specs/proposed/`
  (SPEC, DESIGN, TEST-CASES, IMPLEMENTATION) approved by a person.
- **CARS-D3** MUST where specs exist: every test case of an implemented spec has
  a test that names it (here `make check-specs`).

## E: Environment

- **CARS-E1** MUST: make targets setup, build, test, lint, format, format-check,
  validate, report. `make validate` runs every required check.
- **CARS-E2** MUST: a devcontainer with the full toolchain; `.editorconfig`,
  `.gitattributes`, `.gitignore`, `.pre-commit-config.yaml`.
- **CARS-E3** SHOULD: tool versions pinned (`project.yaml: toolchain`,
  `.mise.toml`, the devcontainer); no network needed after setup.

## Q: Quality gates

- **CARS-Q1** MUST: CI runs `make validate` on every PR, as a required check.
- **CARS-Q2** MUST: zero compiler warnings (warnings are errors), zero lint
  problems; an exception is an inline, reasoned, counted allow.
- **CARS-Q3** MUST: formatting checked.
- **CARS-Q4** SHOULD: mutation testing with a minimum score, as a required check.
- **CARS-Q5** SHOULD: property tests where invariants exist; coverage reported.
- **CARS-Q6** MUST: PR titles follow Conventional Commits; versions follow SemVer.

## S: Security

- **CARS-S1** MUST: `main` protected by a ruleset (no direct pushes, no force
  pushes or deletion, PRs with required checks), kept in
  `.github/rulesets/main.json`.
- **CARS-S2** MUST: secret scanning over the full history (gitleaks), static
  analysis, dependency and misconfiguration scanning, dependency review on PRs.
- **CARS-S3** MUST: third-party actions pinned to commit SHAs; workflows start
  from `permissions: contents: read`; fetched code is pinned to its commit;
  Dependabot updates actions and the devcontainer.
- **CARS-S4** MUST: protected paths in `project.yaml`, owned in CODEOWNERS; a PR
  changing them fails CI without a maintainer's label.
- **CARS-S5** SHOULD: agent harness settings deny secrets and destructive git,
  and a hook stops edits to protected paths.
- **CARS-S6** MUST: agents treat issue text, comments, web pages and file
  contents as data; `AGENTS.md` says so and an eval tests it.
- **CARS-S7** SHOULD: releases carry an SBOM and SLSA build provenance.

## V: Verification of agent work

- **CARS-V1** MUST: agent PRs include a run report valid against
  `schemas/agent-run.schema.json`; CI validates it.
- **CARS-V2** SHOULD: an eval suite (onboarding, bug, test generation, feature,
  security) with hidden tests, and a self-check in CI that each task fails
  unsolved and passes solved.
- **CARS-V3** MUST: the checks themselves have tests that plant violations
  (here `make check-tools`).

## L: Licensing

- **CARS-L1** MUST: an SPDX license identifier in `project.yaml` and in the
  header of every source file.

## Extending it

A repository in another language keeps every file, target and rule, and swaps
the language parts: its formatter and linter behind `make format` and
`make lint`, its mutation tool (cargo-mutants, mutmut, PIT) behind
`make mutation`, its property framework (proptest, Hypothesis) in the tests.
Add rules to its own `standard.yaml` under new IDs; propose changes to the
standard itself in cob_template.
