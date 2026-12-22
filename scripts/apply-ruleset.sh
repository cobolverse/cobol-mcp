#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Apply .github/rulesets/main.json to a repository (needs admin rights).
#
#   scripts/apply-ruleset.sh cobolverse/<repo>
#
# What it enforces on the default branch: no deletion, no force push, linear
# history, changes only through PRs with green required checks, one approving
# review from a code owner (dismissed by new pushes). Repository admins can
# bypass the review through a PR, which GitHub records as a bypass; that lets
# a single maintainer merge. Add a second maintainer and remove the bypass to
# make the independent review mandatory for everyone.
#
# Settings > Rules > Rulesets > Import a ruleset takes the same file.
set -euo pipefail
repo=${1:?usage: scripts/apply-ruleset.sh owner/repo}
cd "$(dirname "$0")/.."
id=$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name == "main") | .id' || true)
if [ -n "$id" ]; then
  gh api -X PUT "repos/$repo/rulesets/$id" --input .github/rulesets/main.json >/dev/null
  echo "Updated ruleset main ($id) on $repo"
else
  gh api -X POST "repos/$repo/rulesets" --input .github/rulesets/main.json >/dev/null
  echo "Created ruleset main on $repo"
fi
