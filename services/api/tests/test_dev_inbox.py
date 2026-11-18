"""The dev SMS inbox must not exist outside development."""

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.core.ratelimit import MemoryRateLimiter
from app.main import create_app
from tests.api_helpers import FakeSms


async def test_dev_inbox_is_not_found_in_production(app_engine: AsyncEngine) -> None:
    settings = Settings(jwt_secret="p" * 40, env="prod", cookie_secure=True)
    app = create_app(
        settings=settings, engine=app_engine, sms=FakeSms(), limiter=MemoryRateLimiter()
    )
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="https://t") as c:
            res = await c.get("/api/v1/dev/sms/0551234567")
    assert res.status_code == 404
    assert res.json()["message"] == "غير موجود."
