"""Database bootstrap, run with the OWNER connection (never by the app at runtime):

1. ensure the runtime role exists: LOGIN, NOSUPERUSER, NOBYPASSRLS, owns nothing
2. run Alembic migrations (tables, RLS policies, grants)

Usage: python -m app.db.bootstrap   (reads MIGRATION_DATABASE_URL and APP_DB_PASSWORD)
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.schema import APP_ROLE

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def _ensure_app_role(owner_url: str, app_password: str) -> None:
    engine = create_async_engine(owner_url)
    try:
        async with engine.begin() as conn:
            exists = (
                await conn.execute(
                    text("select 1 from pg_roles where rolname = :r"), {"r": APP_ROLE}
                )
            ).first()
            verb = "alter" if exists else "create"
            # Role DDL cannot take bind parameters; the password is quoted as a literal.
            await conn.execute(
                text(
                    f"{verb} role {APP_ROLE} login password {_sql_literal(app_password)} "
                    "nosuperuser nobypassrls nocreatedb nocreaterole noinherit"
                )
            )
    finally:
        await engine.dispose()


def run_migrations(owner_url: str) -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    cfg.set_main_option("sqlalchemy.url", owner_url.replace("%", "%%"))
    command.upgrade(cfg, "head")


def bootstrap_database(owner_url: str, app_password: str) -> None:
    if not app_password:
        raise SystemExit("APP_DB_PASSWORD is required")
    asyncio.run(_ensure_app_role(owner_url, app_password))
    run_migrations(owner_url)


if __name__ == "__main__":
    bootstrap_database(os.environ["MIGRATION_DATABASE_URL"], os.environ.get("APP_DB_PASSWORD", ""))
