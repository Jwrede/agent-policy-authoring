"""Start the CAP service (cap/) with a fresh in-memory database on a port the server picks itself.

The server is started with PORT=0 and the port is read from its own "server listening on" line, so
parallel runs can never end up talking to each other's server (a free-port probe followed by a
health check can: if two servers race for the same port, the loser exits, and its health check may
already have been answered by the winner)."""

from __future__ import annotations

import os
import queue
import re
import subprocess
import threading
import time
from pathlib import Path

CAP_DIR = Path(__file__).resolve().parent.parent.parent / "cap"
LISTENING = re.compile(r"server listening on \{ url: 'http://localhost:(\d+)' \}")


class CapServer:
    def __init__(self, env: dict | None = None):
        self.env = env or {}
        self.proc: subprocess.Popen | None = None
        self.port: int | None = None
        self.url = ""

    def __enter__(self) -> "CapServer":
        cds = CAP_DIR / "node_modules" / ".bin" / "cds-serve"
        if not cds.exists():
            raise RuntimeError(f"{cds} missing: run `npm ci` in {CAP_DIR}")
        self.proc = subprocess.Popen([str(cds)], cwd=CAP_DIR, env={**os.environ, "PORT": "0", **self.env},
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._pump, args=(lines,), daemon=True).start()
        deadline, seen = time.monotonic() + 60, []
        while time.monotonic() < deadline:
            try:
                line = lines.get(timeout=0.5)
            except queue.Empty:
                if self.proc.poll() is not None:
                    break
                continue
            if line is None:
                break
            seen.append(line)
            m = LISTENING.search(line)
            if m:
                self.port = int(m.group(1))
                self.url = f"http://127.0.0.1:{self.port}/odata/v4/erp"
                return self
        self.__exit__()
        raise RuntimeError("CAP server did not start: " + "".join(seen)[-500:])

    def _pump(self, lines: queue.Queue) -> None:
        for line in self.proc.stdout:
            lines.put(line)
        lines.put(None)

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
