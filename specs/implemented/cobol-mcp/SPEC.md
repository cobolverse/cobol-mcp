---
id: cobol-mcp
title: An MCP server that gives a model real COBOL tools
status: implemented
owner: "@iladin"
approved_by: "@iladin"
interfaces: [cobol-mcp]
---

# The COBOL MCP server

`approved_by` records the request ("Cobolverse MCP server: let Claude compile,
test, reduce and explain COBOL with your tools", 2026-12-22). The details below
are for review in the pull request that adds them.

## Problem

A model that writes or explains COBOL is guessing until something runs it. The
cobolverse has the compilers and tools to check, but no way for a model's
client to call them.

## Behaviour

### The protocol

MCP over stdio: one JSON message a line. Two eras are served, decided for each
request:

- with `io.modelcontextprotocol/protocolVersion` in `_meta`: revision
  2026-07-28. `server/discover`, `tools/list` and `tools/call` work; results have
  `resultType`; `ping` and `initialize` don't exist. Another version is error
  -32022 with the versions that would work.
- without it: 2024-11-05 to 2025-11-25, with the `initialize` handshake. An
  unknown version is offered the newest of these.

Calls run at the same time as each other. A call with a `progressToken` reports
what it is doing. A cancelled call stops what it started and gets no answer.
When the client goes away, everything stops. A mistake in a call's arguments, or
one the model can fix, is a result with `isError`; an unknown tool or a
malformed message is a protocol error; a fault in the server is -32603, with
details on stderr only.

### The program

Every tool but `cobol_toolchain` takes `source` or `path`, and optionally
`copybooks` (name to text) and `format` (`auto`, `fixed`, `free`). `path` must
lead, with links followed, to a file under one of the `--root` directories
(default: the working directory). Copybooks beside the file, in `copy/`,
`copybooks/`, `copylib/` or `cpy/`, and those cobpkg has fetched, are found. The
tools work on a scratch copy, which is deleted after the call.

### The tools

| Tool | Answers |
|---|---|
| `compile_cobol` | `compiles`, and `diagnostics`: severity, line, message, source line, and the file if it's a copybook |
| `run_cobol` | `stdout`, `stderr`, `exit_code`, files the program wrote, and why it was stopped, if it was. GnuCOBOL's run-time checks are on |
| `test_cobol` | each cutlass test's result; with `coverage`, lines and branches that didn't run |
| `lint_cobol` | `findings` from `cobc -Wall`, cobredef and cobprune, and `not_checked` with why |
| `explain_cobol` | without `name`: paragraphs, what they do, fall-throughs, paragraphs that never run, record sizes. With `name`: one paragraph and who gets there, or one field, who changes and uses it, and its bytes |
| `trace_cobol_field` | each change to a field during a run: line, from, to |
| `compare_cobol_compilers` | `agree`, the first line that differs, and `rejected_by` for compilers that turn the program down |
| `reduce_cobol` | the smallest program found that still shows the problem: `rejected`, `crash`, `output`, `disagree` or `only_one_rejects` |
| `cobol_toolchain` | compilers and tools, installed or how to get them |

A reduced program is checked again before it is returned. It shows the same
message, or the same kind of difference, and has no error the original didn't
have. If time runs out, the smallest so far is returned with `finished: false`.

A compiler or tool that is missing is an `isError` that says how to install it.

### Limits

A program gets 10 seconds by default (1 to 300), 200,000 bytes of output, and
none of the server's environment variables. Going over stops it and everything
it started, and the answer says so. This is not a sandbox (`SECURITY.md`).

### The command

`cobol-mcp` serves. `cobol-mcp setup [--system]` fetches and builds the tools,
and `cobol-mcp doctor` says what is missing. Without `setup`, a tool is fetched
the first time something needs it.

## Compatibility

New. The interface is `experimental` until a first release.

## Non-goals

Editing the person's files, HTTP transport, resources and prompts, building
packages, a sandbox.
