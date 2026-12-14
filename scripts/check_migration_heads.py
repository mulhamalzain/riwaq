"""Fails unless the Alembic migrations have exactly one head (owner batch 2026-12-16).

Two migrations with the same `down_revision` would leave two heads: `upgrade head` then refuses
to run and the database never reaches the new tables. Part of `python scripts/tasks.py verify`.

  cd services/api
  uv run python ../../scripts/check_migration_heads.py [migrations folder]
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

DEFAULT = Path(__file__).resolve().parents[1] / "services" / "api" / "migrations"


def heads(folder: Path) -> list[str]:
    cfg = Config()
    cfg.set_main_option("script_location", str(folder))
    return list(ScriptDirectory.from_config(cfg).get_heads())


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    found = heads(folder)
    print(f"migration heads: {len(found)} ({', '.join(sorted(found))})")
    return 0 if len(found) == 1 else 1


if __name__ == "__main__":
    sys.exit(main())
