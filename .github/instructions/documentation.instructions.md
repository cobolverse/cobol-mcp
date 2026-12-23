---
applyTo: "**/*.md"
---

# Documentation

- Every statement must be true of the code today. When the code changes, the
  docs it makes wrong change in the same PR.
- Numbers (test counts, scores, timings) come from a run, not memory; say
  which command produced them.
- Don't edit generated files (`project.yaml: generated`, e.g.
  `docs/architecture.mmd`); run `make docs`.
- Markdown is checked by markdownlint (`.markdownlint.yaml`) in pre-commit.
- Keep `CHANGELOG.md` under "Unreleased" in Keep a Changelog form.
