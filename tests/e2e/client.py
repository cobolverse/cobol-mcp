# SPDX-License-Identifier: MIT
"""A small MCP client that starts the real server, as Claude does.

COBOL_MCP_COMMAND names another way to start it, such as the container
(make e2e-container). Its working directory has the files in examples/.
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}


class ToolFailed(Exception):
    """The tool answered isError, with this text."""


class Client:
    def __init__(self):
        command = os.environ.get("COBOL_MCP_COMMAND")
        self.process = subprocess.Popen(
            shlex.split(command) if command else
            [sys.executable, "-m", "cobol_mcp"],
            cwd=EXAMPLES, env={**os.environ, "PYTHONPATH": str(ROOT)},
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.last = 0
        self.notes: list[dict] = []

    def send(self, message: dict) -> None:
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message})
                                 + "\n")
        self.process.stdin.flush()

    def start(self, method: str, **params) -> int:
        self.last += 1
        params["_meta"] = {**META, "progressToken": self.last}
        self.send({"id": self.last, "method": method, "params": params})
        return self.last

    def answer(self, ident: int) -> dict:
        for line in self.process.stdout:
            m = json.loads(line)
            if "id" not in m:
                self.notes.append(m["params"])
            elif m["id"] == ident:
                return m
        raise EOFError("the server stopped")

    def call(self, name: str, /, **arguments) -> dict:
        r = self.answer(self.start("tools/call", name=name,
                                   arguments=arguments))
        r = r["result"]
        if r.get("isError"):
            raise ToolFailed(r["content"][0]["text"])
        return r["structuredContent"]

    def close(self) -> int:
        self.process.stdin.close()
        self.process.stdout.close()
        return self.process.wait(timeout=20)
