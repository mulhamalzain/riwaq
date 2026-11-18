from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.auth.router import router as auth_router
from app.auth.sms import DisabledSms, LogSms, SmsSender
from app.config_engine.router import router as config_router
from app.core.config import Settings
from app.core.deps import public
from app.core.errors import install_error_handlers
from app.core.messages import message
from app.core.ratelimit import RateLimiter, RedisRateLimiter
from app.tenancy.router import router as tenancy_router

health_router = APIRouter(prefix="/api/v1")


@health_router.get("/health", dependencies=[Depends(public())])
def health() -> dict[str, str]:
    return {"status": "ok", "message": message("OK")}


def create_app(
    settings: Settings | None = None,
    engine: AsyncEngine | None = None,
    sms: SmsSender | None = None,
    limiter: RateLimiter | None = None,
) -> FastAPI:
    """Build the app. Tests inject their own engine/SMS/limiter; production builds them
    from environment settings at startup."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        conf = settings or Settings()  # type: ignore[call-arg]  # read from env
        own_engine = engine is None
        db = engine or create_async_engine(conf.database_url, pool_pre_ping=True)
        redis = None if limiter else Redis.from_url(conf.redis_url)
        app.state.settings = conf
        app.state.engine = db
        app.state.sessionmaker = async_sessionmaker(db, expire_on_commit=False)
        app.state.sms = sms or (DisabledSms() if conf.env == "prod" else LogSms())
        app.state.limiter = limiter or RedisRateLimiter(redis)  # type: ignore[arg-type]
        try:
            yield
        finally:
            if redis is not None:
                await redis.aclose()
            if own_engine:
                await db.dispose()

    app = FastAPI(
        title="riwaq-api",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(tenancy_router)
    app.include_router(config_router)
    return app


app = create_app()
