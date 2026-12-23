# Design: cobol-mcp

## Components

`server` (`cobol_mcp/`), `site` and `tests`. The server depends on neither.
`docs/ARCHITECTURE.md` describes each file.

## Interfaces

What the server relies on. `tests/e2e/` checks it with the real ones.

| Program | Used |
|---|---|
| cobc | `-x -debug -Wall`, `-fsyntax-only`; `file:line: severity: message [-Wcode]` |
| gcobol | `-ffixed-form`, `-fsyntax-only`; `file:line:col: severity: message` |
| cobol2rust | `-o`, `-I`; `error: file:line: message` |
| ferrobol | `--no-run`; `parse error: ...`; copybooks in `copybooks/` beside the program |
| cutlass | `--junit`, `--compiler` |
| cobcov, cobrewind | as corn uses them, with `--json` |
| cobredef, cobprune | through corn's `lint` |
| cobls | `layout --tsv` |
| cobfront | `parse --compact`: the syntax tree as JSON |
| cobreduce | an interestingness test: `reduce.py` run as a program |

## Alternatives considered

`docs/DESIGN_DECISIONS.md`, ADR-001 to ADR-005.

## Risks

- **A program does harm.** Limits on the host, a container without a network for
  the rest, and tool annotations so that clients can ask first.
- **A tool fails and the program looks fine.** TC-LINT-002 and TC-DIFF-001.
- **A reduction drifts to another problem.** TC-RED-001 to TC-RED-003 and
  TC-REDUCE-002.
- **Something keeps running.** TC-RUN-002, TC-MCP-013 and TC-MCP-014.
