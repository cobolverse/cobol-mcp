# SPDX-License-Identifier: MIT
"""Run other programs without letting them hang, flood or outlive the server.

Everything the server starts goes through run(): its own process group, a time
limit, a cap on how much output is kept, and a cancel switch.
"""

from __future__ import annotations

import os
import signal
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass

OUTPUT_LIMIT = 200_000          # bytes kept of each stream
FILE_LIMIT_BLOCKS = 131_072     # 64 MB in 512-byte blocks: a file it writes
POSIX = os.name == "posix"


class Cancelled(Exception):
    """The client gave up on this request."""


class Context:
    """What one tool call may use: progress messages and cancellation."""

    def __init__(self, progress=None):
        self._progress = progress
        self._lock = threading.Lock()
        self._processes: set[subprocess.Popen] = set()
        self.cancelled = threading.Event()

    def progress(self, message: str) -> None:
        if self._progress:
            self._progress(message)

    def check(self) -> None:
        if self.cancelled.is_set():
            raise Cancelled

    def cancel(self) -> None:
        self.cancelled.set()
        with self._lock:
            for p in self._processes:
                kill_group(p)

    def add(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._processes.add(p)
        if self.cancelled.is_set():  # it came in while we were starting
            kill_group(p)

    def remove(self, p: subprocess.Popen) -> None:
        with self._lock:
            self._processes.discard(p)


@dataclass
class Result:
    returncode: int | None      # None: stopped by us
    stdout: str
    stderr: str
    seconds: float
    timed_out: bool = False
    truncated: bool = False     # stopped for writing too much

    @property
    def signal(self) -> str | None:
        if self.returncode is None or self.returncode >= 0:
            return None
        try:
            return signal.Signals(-self.returncode).name
        except ValueError:
            return f"signal {-self.returncode}"


def kill_group(p: subprocess.Popen) -> None:
    try:
        if POSIX:
            os.killpg(p.pid, signal.SIGKILL)
        else:
            p.kill()
    except (ProcessLookupError, PermissionError):
        pass


def run(argv: list[str], *, cwd=None, env=None, stdin: str = "",
        timeout: float, ctx: Context | None = None,
        limit: int = OUTPUT_LIMIT) -> Result:
    """Run argv. FileNotFoundError if there is no such program."""
    ctx = ctx or Context()
    ctx.check()
    if POSIX:
        # No core dumps, and no file larger than the limit.
        argv = ["/bin/sh", "-c",
                f'ulimit -c 0; ulimit -f {FILE_LIMIT_BLOCKS}; exec "$@"',
                "sh", *argv]
    start = time.monotonic()
    with tempfile.TemporaryFile() as given:
        given.write(stdin.encode("utf-8", "surrogateescape"))
        given.seek(0)
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=given,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=POSIX)
    ctx.add(p)
    kept: dict[str, bytearray] = {"out": bytearray(), "err": bytearray()}
    flooded = threading.Event()

    def read(stream, name: str) -> None:
        with stream:
            while chunk := stream.read1(65536):
                room = limit - len(kept[name])
                kept[name] += chunk[:room]
                if len(chunk) > room:
                    flooded.set()
                    kill_group(p)
                    return

    readers = [threading.Thread(target=read, args=a, daemon=True)
               for a in ((p.stdout, "out"), (p.stderr, "err"))]
    for t in readers:
        t.start()
    timed_out = False
    try:
        p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        # The whole group, so nothing it started lives on or holds a pipe.
        kill_group(p)
        p.wait()
        for t in readers:
            t.join(timeout=5)
        ctx.remove(p)
    ctx.check()
    stopped = timed_out or flooded.is_set()
    return Result(None if stopped else p.returncode,
                  text(kept["out"]), text(kept["err"]),
                  round(time.monotonic() - start, 3), timed_out,
                  flooded.is_set())


def text(raw: bytes | bytearray) -> str:
    return bytes(raw).decode("utf-8", "replace")


def program_env(home: str) -> dict[str, str]:
    """The environment a user's program gets. Not the server's own: that can
    hold tokens, and the program's output goes to a model."""
    keep = ("PATH", "LANG", "LC_ALL", "TZ", "LD_LIBRARY_PATH",
            "DYLD_LIBRARY_PATH", "SYSTEMROOT")
    env = {k: v for k, v in os.environ.items()
           if k in keep or k.startswith("COB_")}
    return {**env, "HOME": home, "TMPDIR": home}
