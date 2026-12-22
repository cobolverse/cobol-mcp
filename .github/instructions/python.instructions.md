---
applyTo: "**/*.py"
---

# Python

- `cobol_mcp/` imports only the standard library, Python 3.11+.
- `cobol_mcp/corn.py` is a copy of corn's. Change it in cobolverse/corn.
- Something the caller can act on raises `ToolError` and says what to do next.
- Never let a tool's failure look like a clean result.
- Commands are lists, never shell strings, and run through `runner.run`.
- Nothing but `server.py` writes to stdout: it is the protocol.
- `make lint` checks the house style (`tools/house_style.py`).
