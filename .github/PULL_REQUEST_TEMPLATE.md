## What and why

<!-- One paragraph. Link the spec (specs/...) or issue (#n). -->

## How it was verified

- [ ] `make validate` passes
- [ ] `make e2e` passes (if `cobol_mcp/` changed)
- [ ] every new or changed behaviour has a test naming its `TC-` case
- [ ] bug fix: the new test fails without the fix

## Checklist

- [ ] spec approved before implementation (or: a bug fix restoring specified behaviour)
- [ ] `CHANGELOG.md` (Unreleased) and docs updated
- [ ] no test deleted, skipped or weakened; no warning silenced
- [ ] no protected path changed (or: the reason is below, and a maintainer will add `approved: protected-paths`)
- [ ] no new dependency (or: why it's needed is below)

## Agent run report

<!-- Agents: `make report ...` and commit agent-runs/<file>.json. Name the file here.
     Humans: delete this section. -->

## Limitations

<!-- What you didn't do, couldn't check, or aren't sure of. "None" is an answer. -->
