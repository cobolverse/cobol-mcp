---
applyTo: ".github/workflows/**,.github/rulesets/**,.github/CODEOWNERS,.claude/**"
---

# Security-sensitive configuration

These paths are protected (`project.yaml: protected_paths`). Don't change them
unless the person explicitly asked for this change; the PR needs the
`approved: protected-paths` label and the code owners' review.

If you do change a workflow:

- top-level `permissions: {contents: read}`, more only per job and only what
  the job needs;
- pin every third-party action to a full commit SHA with the version in a
  comment (`@<sha> # v1.2.3`);
- `persist-credentials: false` on checkout;
- never put `${{ github.event.* }}` inside `run:`; pass it through `env:`;
- never `pull_request_target`.

`make check-workflows` and zizmor (security.yml) enforce these.
