# Architecture

`project.yaml` is the source of truth, `docs/architecture.mmd` is generated
from it, and `make check-architecture` compares both with the imports.

## Components

| Component | Path | Rule |
|---|---|---|
| server | `cobol_mcp/` | imports only the standard library, and nothing else here |
| site | `site/` | may import `cobol_mcp` to call the tools |
| tests | `tests/` | may import `cobol_mcp` |

## Inside the server

| File | Job |
|---|---|
| `__main__.py` | the command line: serve, `setup`, `doctor` |
| `server.py` | MCP on stdin and stdout: both protocol eras, a thread per call, progress, cancelling |
| `tools.py` | the nine tools: descriptions, schemas, and what each one does |
| `workspace.py` | which files may be read, and the scratch copy a call works in |
| `compilers.py` | how to call each compiler and read its messages |
| `explain.py` | control flow and data facts from cobfront's syntax tree |
| `reduce.py` | what "still shows the problem" means, asked by cobreduce thousands of times |
| `toolbox.py` | finds and runs the cobolverse tools, through `corn.py` |
| `runner.py` | runs one program, with limits, and stops all of it |
| `corn.py` | corn's tool list and fetching, copied from cobolverse/corn at `f107c00` |

## A call

```text
tools/call        server.py: checks the message, starts a thread
  tools.call      checks the arguments against the schema
  Opener.open     resolves paths inside the roots, copies into a scratch directory
  the tool        compilers.build, toolbox.run, ...
  relabel         scratch paths in messages become the caller's paths again
  close           deletes the scratch directory
result            the same JSON as structuredContent and as text
```

A mistake the caller can fix raises `ToolError` and becomes a result with
`isError`, so the model reads it. Anything else is an internal error, with the
traceback on stderr.

## Limits on what runs

Each program is its own process group, started without the server's environment.
Time, output, file size and core dumps are limited. When the time is up, the
call is cancelled or the client goes away, the whole group is killed. Nothing
but `server.py` can write to stdout: file descriptor 1 is pointed at stderr
as soon as the server starts.
