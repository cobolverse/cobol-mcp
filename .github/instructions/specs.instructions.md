---
applyTo: "specs/**"
---

# Specs

- Start from `specs/_template/`; a spec is four files.
- A new spec goes in `specs/proposed/<id>/` with `status: proposed`. Only a
  person sets `approved_by`.
- Each test case gets an ID matching `project.yaml: specs.test_case_pattern`.
- When it's built: move the folder to `specs/implemented/`, set
  `status: implemented`, fill in `IMPLEMENTATION.md`.
