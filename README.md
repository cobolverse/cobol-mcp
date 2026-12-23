# cobol-mcp

**COBOL tools for Claude, or any other MCP client: compile, run, test, lint,
explain, trace, compare and reduce COBOL with real compilers.**

[![CI](https://github.com/cobolverse/cobol-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/cobolverse/cobol-mcp/actions/workflows/ci.yml)
[![Security](https://github.com/cobolverse/cobol-mcp/actions/workflows/security.yml/badge.svg)](https://github.com/cobolverse/cobol-mcp/actions/workflows/security.yml)

See each tool's real answers: <https://cobolverse.github.io/cobol-mcp/>

## Install

The container has everything, and the programs it runs can reach neither your
files nor your network:

```sh
claude mcp add cobol -- docker run -i --rm --network none ghcr.io/cobolverse/cobol-mcp
```

To let the tools read the COBOL in the current project, mount it read-only:

```sh
claude mcp add cobol -- docker run -i --rm --network none -v "$PWD:/work:ro" ghcr.io/cobolverse/cobol-mcp
```

Or run it on your own computer, with [uv](https://docs.astral.sh/uv/):

```sh
uvx --from git+https://github.com/cobolverse/cobol-mcp cobol-mcp setup --system
claude mcp add cobol -- uvx --from git+https://github.com/cobolverse/cobol-mcp cobol-mcp
```

`setup --system` installs GnuCOBOL, git and Rust with apt, dnf or brew, then
fetches and builds the tools into `~/.corn`, which takes a minute or two.

For Claude Desktop, put the same command in `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "cobol": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "--network", "none", "ghcr.io/cobolverse/cobol-mcp"]
    }
  }
}
```

## The tools

| Tool | Does | With |
|---|---|---|
| `compile_cobol` | errors and warnings, each with its line | GnuCOBOL, gcobol, cobol2rust or ferrobol |
| `run_cobol` | output, exit code, files written; mistakes name their line | the same |
| `test_cobol` | unit tests on single paragraphs, with coverage | [cutlass](https://github.com/cobolverse/cutlass), [cobcov](https://github.com/cobolverse/cobcov) |
| `lint_cobol` | warnings, numbers read through the wrong REDEFINES, unused data | cobc, [cobredef](https://github.com/cobolverse/cobredef), [cobprune](https://github.com/cobolverse/cobprune) |
| `explain_cobol` | control flow, dead paragraphs, who changes a field, byte layout | [cobfront](https://github.com/cobolverse/cobfront), [cobls](https://github.com/cobolverse/cobls) |
| `trace_cobol_field` | every change to a field in a run: line, old value, new value | [cobrewind](https://github.com/cobolverse/cobrewind) |
| `compare_cobol_compilers` | whether the compilers agree, and the first line that differs | all of them |
| `reduce_cobol` | the smallest program that still shows a problem | [cobreduce](https://github.com/cobolverse/cobreduce) |
| `cobol_toolchain` | what is installed | |

Every tool takes the program as text (`source`) or as a file (`path`), with its
copybooks, in fixed or free format. They work on a copy and never change your
files.

## Safety

Running COBOL means running code. On your own computer the server limits a
program's time, output and file size, hides your environment variables from
it, and only reads files under the directories you give with `--root`
(default: the current one). It is not a sandbox: a program can still open any
file you can. Use the container for programs you don't trust. More in
[SECURITY.md](SECURITY.md).

## Limits

- Coverage, tracing and `explain_cobol` read programs with cobol2rust and
  cobfront, which accept less COBOL than cobc. A program they can't read gets an
  error that says so.
- `lint_cobol` lists what it couldn't check, for example cobprune with COPY.
  That never counts as clean.
- `trace_cobol_field` and coverage can't give a program keyboard input.
- gcobol and ferrobol are optional outside the container.
- Linux and macOS; on Windows, use the container or WSL. CI tests Linux only.

## Related

[corn](https://github.com/cobolverse/corn) drives the same tools from a
terminal, and this server uses corn's code to fetch them at commits that were
tested together. [couple-relay](https://github.com/cobolverse/couple-relay) is
an MCP server written in COBOL.

## Working on it

`make validate` runs every offline check, `make e2e` the real tools, and
`make container e2e-container` the same tests with all four compilers. Start
with [AGENTS.md](AGENTS.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

MIT licensed.
