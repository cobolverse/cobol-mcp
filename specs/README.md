# Specifications

Decide what to build before building it. Every change to behaviour starts as a
spec here, and a human approves the spec before anyone (human or agent)
implements it.

```text
specs/
  _template/            copy this to start a spec
  proposed/<name>/      written, not yet built (status: proposed or approved)
  implemented/<name>/   built; its test cases are tests in tests/
```

Each spec is four files:

| File | Says | Written by |
|---|---|---|
| `SPEC.md` | What and why: behaviour, inputs, outputs, errors, non-goals | architect |
| `DESIGN.md` | How: components touched, interfaces, alternatives rejected | architect |
| `TEST-CASES.md` | The cases that prove it, each with an ID like `TC-LINT-001` | architect, tester |
| `IMPLEMENTATION.md` | What was built, where, and what's left | developer |

## The workflow

1. A person describes what they want (an issue, or a message to an agent).
2. The **architect** agent reads `project.yaml` and `docs/ARCHITECTURE.md`, then
   writes `specs/proposed/<name>/` from `_template/`, with `status: proposed`.
3. A person reviews the spec PR. Approving it means merging it with
   `status: approved` and their handle in `approved_by`.
4. The **developer** agent implements it, writes a test for every `TC-` ID,
   moves the folder to `specs/implemented/`, sets `status: implemented` and
   fills in `IMPLEMENTATION.md`.
5. The **tester** checks the tests independently; the **reviewer** reviews the diff.
6. CI verifies everything, and a person approves the PR.

## What CI checks (`make check-specs`)

- Every spec folder has all four files, and `SPEC.md`'s front matter is valid.
- `status` matches the folder: `implemented/` means `implemented`.
- An `implemented` spec was approved (`approved_by` is set).
- Every `TC-` ID in an implemented spec's `TEST-CASES.md` appears in a test
  under `tests/`, and every `TC-` ID a test claims exists in some spec.
- Every interface in `project.yaml` points at an implemented spec.
