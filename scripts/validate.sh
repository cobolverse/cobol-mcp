#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Every required check, in the order CI runs them. Run before every PR.
#
#   scripts/validate.sh          the required gate (what CI's "validate" runs)
#   FULL=1 scripts/validate.sh   also the end-to-end tests and the eval selfcheck
#
# Writes build/validate.json: each step, pass/fail, seconds.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
mkdir -p build

steps=(format-check lint check-architecture check-specs check-standard
       check-tools build test)
if [ "${FULL:-0}" = 1 ]; then steps+=(e2e eval-selfcheck); fi

results=()
failed=()
for step in "${steps[@]}"; do
  echo "==> make $step"
  start=$SECONDS
  if make --no-print-directory "$step"; then ok=true; else ok=false; failed+=("$step"); fi
  results+=("{\"step\": \"$step\", \"ok\": $ok, \"seconds\": $((SECONDS - start))}")
done

{
  printf '{"steps": [\n  '
  (IFS=,; printf '%s' "${results[*]}" | sed 's/},{/},\n  {/g')
  printf '\n], "ok": %s}\n' "$([ ${#failed[@]} -eq 0 ] && echo true || echo false)"
} > build/validate.json

echo
if [ ${#failed[@]} -ne 0 ]; then
  echo "validate: FAILED: ${failed[*]}"
  echo "Fix these before opening a PR. CI runs the same steps and will fail too."
  exit 1
fi
echo "validate: ok (${#steps[@]} steps)"
