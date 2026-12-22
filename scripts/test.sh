#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run the test suites and write machine-readable results.
#
#   scripts/test.sh           the unit tests (no COBOL, offline)
#   scripts/test.sh e2e       the real tools (cobc, Rust; network the first time)
#   scripts/test.sh unit e2e
#
# Results: build/test-results/<suite>.json and summary.json, which
# tools/agent_report.py reads.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 2
[ $# -eq 0 ] && set -- unit
mkdir -p build/test-results
python3 - "$@" <<'PY'
import json, pathlib, sys, time, unittest
sys.path.insert(0, ".")
out = pathlib.Path("build/test-results")
suites = []
for name in sys.argv[1:]:
    start = time.time()
    tests = unittest.defaultTestLoader.discover(f"tests/{name}", top_level_dir=".")
    r = unittest.TextTestRunner(verbosity=1).run(tests)
    bad = len(r.failures) + len(r.errors)
    if r.testsRun == 0 or r.skipped:
        bad = bad or 1
        print(f"{name}: no tests ran, or some were skipped")
    suites.append({"suite": name, "passed": r.testsRun - bad, "failed": bad,
                   "seconds": round(time.time() - start, 1)})
    (out / f"{name}.json").write_text(json.dumps(suites[-1]) + "\n")
(out / "summary.json").write_text(json.dumps({"suites": suites}, indent=2) + "\n")
for s in suites:
    print(f"{s['suite']:>6}: {s['passed']} passed, {s['failed']} failed")
sys.exit(any(s["failed"] for s in suites))
PY
