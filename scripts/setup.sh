#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Check the toolchain and install what's missing. Safe to run repeatedly.
# The devcontainer runs this on create; CI installs the same packages.
#
#   scripts/setup.sh           check, install with apt when possible
#   scripts/setup.sh --check   check only; exit 1 if anything is missing
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
check_only=${1:-}

APT_PACKAGES=(python3 python3-yaml python3-jsonschema make git shellcheck)
missing=()

need() { # command package
  if command -v "$1" >/dev/null; then
    echo "  ok       $1 ($("$1" --version 2>/dev/null | head -1))"
  else
    echo "  missing  $1 (apt package $2)"
    missing+=("$2")
  fi
}

echo "Toolchain (project.yaml: toolchain):"
need python3 python3
need make make
need git git
need shellcheck shellcheck
for mod in yaml jsonschema; do
  if python3 -c "import $mod" 2>/dev/null; then
    echo "  ok       python3 -m $mod"
  else
    echo "  missing  python3 module $mod (apt package python3-$mod)"
    missing+=("python3-$mod")
  fi
done

for cmd in cobc rustc cargo; do
  command -v "$cmd" >/dev/null || echo "  absent   $cmd (only make e2e and make site need it: python3 -m cobol_mcp setup --system)"
done

if [ ${#missing[@]} -eq 0 ]; then
  if [ -d .git ] && command -v pre-commit >/dev/null; then
    pre-commit install --install-hooks >/dev/null && echo "  ok       pre-commit hooks installed"
  fi
  echo "setup: ok. Next: make validate"
  exit 0
fi

if [ "$check_only" = --check ]; then
  echo "setup: missing ${missing[*]}"
  exit 1
fi

if command -v apt-get >/dev/null; then
  SUDO=""
  [ "$(id -u)" -ne 0 ] && SUDO=sudo
  echo "Installing: ${missing[*]}"
  $SUDO apt-get update -qq && $SUDO apt-get install -y -qq "${missing[@]}"
  exec "$0" --check
fi
echo "setup: install ${missing[*]} (or open the repo in its devcontainer)."
echo "Everything this repo needs: ${APT_PACKAGES[*]}"
exit 1
