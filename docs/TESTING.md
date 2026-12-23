# Testing

| Suite | Where | Run | Proves |
|---|---|---|---|
| Unit | `tests/unit/` | `make test` | the protocol, the limits, and how answers are read, without COBOL |
| End to end | `tests/e2e/` | `make e2e` | the real server, compilers and tools, over stdio |
| Container | `tests/e2e/` | `make e2e-container` | the same, with all four compilers and no network |
| Checks | `tools/tests/` | `make check-tools` | the repository's own checks catch planted violations |

CI requires all of them.

## End-to-end tests

`tests/e2e/client.py` starts the server as a client does. The tests expect exact
results on `examples/`: 7 of 14 lines covered, `922.50` becoming `973.75` on
line 25. If a new `corn.py` changes one, find out why before changing the
expected value. `examples/stock.cbl` is wrong on purpose.

The compilers differ in version between your computer, CI and the container, so
tests don't compare message wording between compilers.

## Traceability

A test's docstring starts with the spec case it proves (`TC-MCP-007`).
`make check-specs` fails if a case has no test, or a test names a case that no
spec has.

## A good test here

- fails when the code is wrong: break the line it covers and watch;
- checks exact values, not "there was an error";
- leaves nothing behind.
