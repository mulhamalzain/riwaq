"""Memory guard for the e2e run (batch 2026-12-09).

Measured on the owner's machine (7.4 GB RAM, Docker limited to 3 GB): with 16-135 MB of free
memory, the same 19 tests failed by timeout on WebKit (16/19), on the iPhone 13 profile (16/19)
and on Chromium (13/19), while the API answered in under 0.5 s; after closing heavy apps (733 MB
free at start) the same WebKit run passed 19/19. The browsers were paging, not the
app being slow. Raising timeouts would only hide that. Instead the run:
  1. unloads the local model (the API asks Ollama to keep it 30 minutes: about 3.3 GB),
  2. refuses to start below a minimum of free memory, saying what to close,
  3. logs free memory every few seconds, so any later timeout can be matched to the memory.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

# Free memory needed before a run (override with E2E_MIN_FREE_MB). Measured 2026-12-09 on the
# same 19 tests (webkit-desktop, 2 workers): starting at 733 MB (500-1073 MB during the run) they
# passed 19/19 in 2.2 min; at 16-135 MB, 3/19.
DEFAULT_MIN_FREE_MB = 700


def available_mb() -> int:
    """Physical memory the OS can hand out now (free + standby), in MB."""
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        windll = ctypes.windll  # type: ignore[attr-defined,unused-ignore]  # Windows only
        windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return int(status.ullAvailPhys // (1024 * 1024))
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def preflight(available: int, minimum: int) -> str | None:
    """None when there is enough free memory; otherwise what to tell the person running it."""
    if available >= minimum:
        return None
    return (
        f"Free memory {available} MB is below the {minimum} MB the e2e run needs: the browsers "
        "would page to disk and time out. Close heavy apps (web browser, Discord, Steam, Notion) "
        "and run again, or set E2E_MIN_FREE_MB."
    )


def _post(url: str, body: bytes) -> None:
    request = urllib.request.Request(  # noqa: S310 - local Ollama address from settings
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30):  # noqa: S310
        pass


def unload_model(base_url: str, model: str, post: Callable[[str, bytes], None] = _post) -> bool:
    """Asks Ollama to drop the model from memory now (keep_alive 0). False when Ollama is not
    running (nothing to unload)."""
    root = base_url.rstrip("/").removesuffix("/v1")
    body = json.dumps({"model": model, "keep_alive": 0}).encode()
    try:
        post(f"{root}/api/generate", body)
    except OSError:
        return False
    return True


class MemoryLog:
    """Writes `time,available_mb` every few seconds to a CSV file until stopped."""

    def __init__(self, path: Path, every: float = 5.0) -> None:
        self.path = path
        self.every = every
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("time,available_mb\n", encoding="utf-8")
        self._thread.start()

    def _run(self) -> None:
        with self.path.open("a", encoding="utf-8") as out:
            while not self._stop.is_set():
                out.write(f"{datetime.now().isoformat(timespec='seconds')},{available_mb()}\n")
                out.flush()
                self._stop.wait(self.every)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


def min_free_mb() -> int:
    return int(os.environ.get("E2E_MIN_FREE_MB", DEFAULT_MIN_FREE_MB))
