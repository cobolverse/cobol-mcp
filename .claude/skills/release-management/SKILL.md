---
name: release-management
description: Prepare and cut a SemVer release of this repo - version choice, CHANGELOG, tag - and verify its SBOM and provenance. Use when asked to release or to prepare release notes.
---
<!-- Generated from .agents/skills/release-management/SKILL.md by tools/sync_agents.py. Edit the source, then run make sync-agents. -->

# Release management

## Purpose

A release whose version, notes and artifacts are true and verifiable.

## Procedure

1. On an up-to-date `main`: `make validate`, `FULL=1 make validate`.
2. Pick the version from `CHANGELOG.md` Unreleased (Semantic Versioning):
   a breaking change to a `stable` interface in `project.yaml` → major;
   new behaviour → minor; fixes only → patch.
3. In a PR: set `__version__` in `cobol_mcp/__init__.py` (the release checks it against the
   tag), rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`, add a new
   empty Unreleased above it, update the compare links. Merge it.
4. **A person pushes the tag** (`git tag -s vX.Y.Z && git push origin vX.Y.Z`):
   releasing is outward-facing, so agents prepare and people publish.
5. `release.yml` re-runs `make validate`, builds, writes an SPDX SBOM, signs
   SLSA build provenance and publishes the release with the CHANGELOG section.
6. Verify: `gh release view vX.Y.Z` and
   `gh attestation verify dist/*.whl -R cobolverse/cobol-mcp`.

## Output

The CHANGELOG PR, then (after the person tags) the release URL and the
attestation check's output.

## Restrictions

Agents don't push tags or publish releases. Never re-use or move a tag.
