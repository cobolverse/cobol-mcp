---
applyTo: "tests/**"
---

# Tests

- `tests/unit/` needs no COBOL and no network. `tests/e2e/` uses the real
  ones.
- A test's docstring starts with its spec case (`TC-MCP-007`). `make
  check-specs` fails if a case has no test, or a test names an unknown case.
- Assert exact values, exit statuses and streams, not "something changed".
- Never delete, skip or loosen a test to get green. If a test is wrong, fix it
  and explain why in the PR.
