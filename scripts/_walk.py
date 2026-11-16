"""Shared file walker for audit scripts."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", ".venv", ".agent", "__pycache__", ".mypy_cache",
             ".ruff_cache", ".pytest_cache", "playwright-report", "test-results", "coverage"}
TEXT_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".html", ".css", ".yml",
                 ".yaml", ".toml", ".txt", ".svg", ".sql", ".j2", ".webmanifest", ".example", ""}


def iter_files(base: Path = ROOT, skip_rel: tuple[str, ...] = ()) -> Iterator[Path]:
    for p in base.rglob("*"):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.parts):
            continue
        rel = p.relative_to(ROOT).as_posix()
        if any(rel.startswith(s) for s in skip_rel):
            continue
        if p.suffix.lower() in TEXT_SUFFIXES or p.name.startswith((".env", "Makefile")):
            yield p
