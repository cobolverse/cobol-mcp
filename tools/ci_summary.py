#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Print a Markdown summary of build/validate.json and the test results,
for the GitHub Actions job summary ($GITHUB_STEP_SUMMARY)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(rel):
    try:
        return json.loads((ROOT / rel).read_text())
    except (OSError, json.JSONDecodeError):
        return None


def main() -> None:
    v = load("build/validate.json")
    print("## make validate\n")
    if not v:
        print("No build/validate.json: validate didn't finish.")
        return
    print("| Step | Result | Seconds |\n|---|---|---|")
    for s in v["steps"]:
        print(f"| `make {s['step']}` | {'pass' if s['ok'] else '**FAIL**'}"
              f" | {s['seconds']} |")
    t = load("build/test-results/summary.json")
    if t:
        print("\n| Suite | Passed | Failed |\n|---|---|---|")
        for s in t["suites"]:
            print(f"| {s['suite']} | {s['passed']} | {s['failed']} |")
    print(f"\n**{'All required checks pass.' if v['ok'] else 'Failed.'}**")


if __name__ == "__main__":
    main()
