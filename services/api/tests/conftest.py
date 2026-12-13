"""Test infrastructure: a real Postgres 16 in a container (PRD 18.1), migrated as the
owner role, with the app connecting as the restricted runtime role."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.postgres import PostgresContainer

from app.ai.provider import FakeProvider
from app.core.config import Settings
from app.core.ratelimit import MemoryRateLimiter
from app.db.bootstrap import bootstrap_database
from app.main import create_app
from tests.api_helpers import FakeSms

# Owner rule 2026-12-13: every test runs on the fake provider and none may reach the real
# Gemini key, even if the shell that starts pytest has it.
os.environ["AI_PROVIDER"] = "fake"
os.environ.pop("GEMINI_API_KEY", None)

APP_PASSWORD = "test-app-password"  # noqa: S105 - throwaway container credential


@pytest.fixture(scope="session")
def pg() -> Iterator[PostgresContainer]:
    with PostgresContainer("postgres:16-alpine", driver="asyncpg") as container:
        yield container


@pytest.fixture(scope="session")
def owner_url(pg: PostgresContainer) -> str:
    return pg.get_connection_url()


@pytest.fixture(scope="session")
def app_url(pg: PostgresContainer) -> str:
    host = pg.get_container_host_ip()
    port = pg.get_exposed_port(5432)
    return f"postgresql+asyncpg://riwaq_app:{APP_PASSWORD}@{host}:{port}/{pg.dbname}"


@pytest.fixture(scope="session", autouse=True)
def _migrated(owner_url: str) -> None:
    os.environ["MIGRATION_DATABASE_URL"] = owner_url
    bootstrap_database(owner_url, app_password=APP_PASSWORD)


@pytest_asyncio.fixture(loop_scope="session", scope="session")
async def owner_engine(owner_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(owner_url)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(loop_scope="session", scope="session")
async def app_engine(app_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(app_url)
    yield engine
    await engine.dispose()


# ----------------------------------------------------------------- API client fixtures


@pytest.fixture
def sms() -> FakeSms:
    return FakeSms()


@pytest_asyncio.fixture(loop_scope="session")
async def client(app_engine: AsyncEngine, sms: FakeSms) -> AsyncIterator[AsyncClient]:
    settings = Settings(
        jwt_secret="test-secret-" + "x" * 32, env="test", master_key="test-master-key"
    )  # noqa: S106
    app = create_app(
        settings=settings,
        engine=app_engine,
        sms=sms,
        limiter=MemoryRateLimiter(),
        ai_provider=FakeProvider(),  # CI never calls a real model
    )
    # ASGITransport does not run lifespan events, so run them explicitly.
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://testserver") as c:
            c._riwaq_sms = sms  # type: ignore[attr-defined]
            yield c
