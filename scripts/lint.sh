#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Static checks: the house style, project.yaml, workflows, shell scripts.
# Zero problems is the only passing result.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
status=0
python3 tools/house_style.py || status=1
python3 tools/project.py || status=1
python3 tools/check_workflows.py || status=1
if command -v shellcheck >/dev/null; then
  if shellcheck -x scripts/*.sh; then
    echo "shellcheck: ok"
  else
    status=1
  fi
else
  echo "shellcheck: not installed, skipped (CI runs it; make setup installs it)"
fi
exit $status
