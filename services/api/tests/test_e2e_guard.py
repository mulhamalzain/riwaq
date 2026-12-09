"""The e2e run's memory guard (batch 2026-12-09, «مهلات WebKit»). Measured on this machine: with
16-135 MB of free memory the same 19 tests failed on WebKit (16/19) and Chromium (13/19) while the
API answered in under 0.5 s. So the run first unloads the local model (the API keeps it 30 min),
refuses to start below a minimum of free memory, and logs free memory while it runs."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import e2e_guard  # noqa: E402


def test_available_memory_is_measured() -> None:
    assert e2e_guard.available_mb() > 0


def test_too_little_memory_stops_the_run() -> None:
    message = e2e_guard.preflight(available=120, minimum=1500)
    assert message is not None
    assert "120" in message and "1500" in message
    assert e2e_guard.preflight(available=2000, minimum=1500) is None


def test_the_local_model_is_unloaded() -> None:
    sent: list[tuple[str, dict[str, object]]] = []

    def post(url: str, body: bytes) -> None:
        sent.append((url, json.loads(body)))

    assert e2e_guard.unload_model("http://localhost:11434/v1", "qwen3.5:4b", post=post)
    assert sent == [
        ("http://localhost:11434/api/generate", {"model": "qwen3.5:4b", "keep_alive": 0})
    ]

    def down(url: str, body: bytes) -> None:
        raise OSError("connection refused")

    assert e2e_guard.unload_model("http://localhost:11434", "qwen3.5:4b", post=down) is False


def test_memory_is_logged_while_the_run_goes(tmp_path: Path) -> None:
    out = tmp_path / "mem.csv"
    log = e2e_guard.MemoryLog(out, every=0.05)
    log.start()
    import time

    time.sleep(0.3)
    log.stop()
    lines = out.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "time,available_mb"
    assert len(lines) >= 3
