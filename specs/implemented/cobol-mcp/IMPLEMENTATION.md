# Implementation: cobol-mcp

- **Code:** `cobol_mcp/`, `Dockerfile`
- **Tests:** `tests/unit/` and `tests/e2e/`; each names its case
- **End to end:** `make e2e` with GnuCOBOL 3.1 and 3.2, and
  `make e2e-container` with all four compilers
- **Clients:** checked by hand with the official Python SDK 1.30.0 (protocol
  2025-11-25) and 2.4.0 (2026-07-28)
- **Deviations from the spec:** none; the spec was written with the code
- **Follow-ups:**
  - ferrobol has no edited pictures, `PERFORM ... THRU` or subscripts in every
    place yet, so it turns down many programs.
  - Nothing has been tried on macOS.
