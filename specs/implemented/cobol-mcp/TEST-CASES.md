# Test cases: cobol-mcp

Each test's docstring is its ID, and `make check-specs` fails until every ID
has one. Paths are under `tests/`.

| ID | Case | Expected | Test |
|---|---|---|---|
| TC-MCP-001 | Handshake, ping and list, 2025-06-18 | the asked version; no `resultType`; a notification gets no answer | `unit/test_protocol.py` |
| TC-MCP-002 | `initialize` with an unknown version | 2025-11-25 is offered | `unit/test_protocol.py` |
| TC-MCP-003 | `server/discover`, 2026-07-28 | versions, `ttlMs`, `cacheScope`, server info in `_meta` | `unit/test_protocol.py` |
| TC-MCP-004 | A version from neither era in `_meta` | -32022 with `supported` and `requested` | `unit/test_protocol.py` |
| TC-MCP-005 | `_meta` without a required key | -32602 | `unit/test_protocol.py` |
| TC-MCP-006 | `ping` and `initialize`, the new way | -32601 | `unit/test_protocol.py` |
| TC-MCP-007 | `tools/list` twice | the same list; object schemas; annotations | `unit/test_protocol.py` |
| TC-MCP-008 | Bad JSON, a batch, unknown method and tool, wrong types | -32700, -32600, -32601, -32602 | `unit/test_protocol.py` |
| TC-MCP-009 | A result with bytes that aren't UTF-8 | valid JSON; text equals `structuredContent` | `unit/test_protocol.py` |
| TC-MCP-010 | A mistake the model can fix | a result with `isError` | `unit/test_protocol.py` |
| TC-MCP-011 | A fault in the server | -32603 without details | `unit/test_protocol.py` |
| TC-MCP-012 | Progress | only with a token, counting up | `unit/test_protocol.py` |
| TC-MCP-013 | Cancelling | the program is killed, no answer, other calls go on | `unit/test_protocol.py` |
| TC-MCP-014 | The client goes away during a call | the program is killed, the server ends | `unit/test_protocol.py` |
| TC-RUN-001 | A program that ends by itself | its output, error output and exit status | `unit/test_parts.py` |
| TC-RUN-002 | Time runs out | it and its children are killed | `unit/test_parts.py` |
| TC-RUN-003 | Endless output | stopped at the limit | `unit/test_parts.py` |
| TC-RUN-004 | Killed by a signal | the signal's name | `unit/test_parts.py` |
| TC-RUN-005 | A secret in the server's environment | the program doesn't see it | `unit/test_parts.py` |
| TC-WS-001 | A path outside the roots, or a link to one | refused | `unit/test_parts.py` |
| TC-WS-002 | A file by path | a copy; its copybook directories; deleted afterwards | `unit/test_parts.py` |
| TC-WS-003 | A copybook named like a path | refused | `unit/test_parts.py` |
| TC-WS-004 | Neither or both of `source` and `path`, or nothing in it | refused | `unit/test_parts.py` |
| TC-WS-005 | Fixed, free and forced format | recognised | `unit/test_parts.py` |
| TC-DIAG-001 | Messages of all four compilers | severity, line, column, code, source line | `unit/test_parts.py` |
| TC-ARG-001 | Arguments that break the schema | a message naming the argument | `unit/test_parts.py` |
| TC-ARG-002 | Very long output | both ends are kept | `unit/test_parts.py` |
| TC-RED-001 | The message, after renaming and shrinking | still matches; another one doesn't | `unit/test_parts.py` |
| TC-RED-002 | A difference between two outputs | compared by kind, not by value | `unit/test_parts.py` |
| TC-RED-003 | A smaller program with an error the original didn't have | refused | `unit/test_parts.py` |
| TC-FLOW-001 | PERFORM | the paragraph returns; the next one doesn't run | `unit/test_parts.py` |
| TC-FLOW-002 | No STOP RUN | falls through is reported | `unit/test_parts.py` |
| TC-FLOW-003 | GO TO the exit of a PERFORM range | returns from it | `unit/test_parts.py` |
| TC-FLOW-004 | GO TO out of a PERFORM | goes on from there | `unit/test_parts.py` |
| TC-TOOL-001 | `cobol_toolchain` | the expected compilers, every tool ready | `e2e/test_real_tools.py` |
| TC-COMP-001 | A good program, each compiler | compiles, no diagnostics | `e2e/test_real_tools.py` |
| TC-COMP-002 | An undefined name, each compiler | an error on line 15 with its source | `e2e/test_real_tools.py` |
| TC-COMP-003 | An error in a copybook | its file and line | `e2e/test_real_tools.py` |
| TC-COMP-004 | Free format, and a program it CALLs | runs | `e2e/test_real_tools.py` |
| TC-EXEC-001 | A good program, each compiler | the same output | `e2e/test_real_tools.py` |
| TC-EXEC-002 | A subscript out of range | exit code 1 and the line | `e2e/test_real_tools.py` |
| TC-EXEC-003 | An endless loop | stopped after `timeout_seconds` | `e2e/test_real_tools.py` |
| TC-EXEC-004 | Keyboard input, a file read and a file written | the new file's text | `e2e/test_real_tools.py` |
| TC-EXEC-005 | `/etc/passwd` as `path` | refused | `e2e/test_real_tools.py` |
| TC-EXEC-006 | Cancelling a real run | the next call works | `e2e/test_real_tools.py` |
| TC-EXEC-007 | ferrobol with a copybook | runs | `e2e/test_real_tools.py` |
| TC-DIFF-001 | Compilers that agree | `agree`; one that can't compile it is in `rejected_by` | `e2e/test_real_tools.py` |
| TC-DIFF-002 | Compilers that don't | the first line that differs | `e2e/test_real_tools.py` |
| TC-UNIT-001 | Passing unit tests with coverage | 2 passed, 7 of 14 lines, which didn't run | `e2e/test_real_tools.py` |
| TC-UNIT-002 | A failing unit test | its name and the values | `e2e/test_real_tools.py` |
| TC-UNIT-003 | A compiler that starts slowly | more time than the tests get; if it still runs out, `coverage` says so | `unit/test_parts.py` |
| TC-LINT-001 | Data nothing uses | a warning on its line | `e2e/test_real_tools.py` |
| TC-LINT-002 | A linter that can't read the program | `not_checked` | `e2e/test_real_tools.py` |
| TC-EXPL-001 | A whole program | what performs what, the paragraph that never runs, record size | `e2e/test_real_tools.py` |
| TC-EXPL-002 | One field | the lines that change it, its offset and length | `e2e/test_real_tools.py` |
| TC-TRACE-001 | A field during a run | each change: line, from, to | `e2e/test_real_tools.py` |
| TC-REDUCE-001 | A crash | much smaller, and crashes the same way | `e2e/test_real_tools.py` |
| TC-REDUCE-002 | A rejected program | much smaller, with only the original error | `e2e/test_real_tools.py` |
| TC-REDUCE-003 | A program without the problem | refused, says why | `e2e/test_real_tools.py` |
| TC-REDUCE-004 | Output that matches | smaller, still prints it | `e2e/test_real_tools.py` |
| TC-REDUCE-005 | One compiler accepts, another doesn't | smaller, still accepted by the first | `e2e/test_real_tools.py` |

## Properties

- Nothing a call started is running, and no scratch directory is left, after
  its answer.
- No tool changes a file of the person's.
