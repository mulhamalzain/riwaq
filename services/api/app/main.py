from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.admin.router import router as admin_router
from app.ai.provider import LLMProvider, get_provider
from app.ai.router import router as ai_router
from app.ai.store import MemoryAiStore, RedisAiStore
from app.auth.router import router as auth_router
from app.auth.sms import DevInboxSms, DisabledSms, LogSms, SmsSender
from app.billing.router import router as billing_router
from app.branding.router import router as branding_router
from app.config_engine.router import router as config_router
from app.core.config import Settings
from app.core.deps import public
from app.core.errors import AppError, install_error_handlers
from app.core.messages import message
from app.core.ratelimit import RateLimiter, RedisRateLimiter
from app.core.storage import MemoryStorage, S3Storage
from app.coredata.router import router as coredata_router
from app.devices.router import router as devices_router
from app.expenses.router import router as expenses_router
from app.marketing.router import router as marketing_router
from app.media.router import router as media_router
from app.pos.catalog_tools import router as catalog_tools_router
from app.pos.coupons import router as coupons_router
from app.pos.gift_cards import router as gift_cards_router
from app.pos.kitchen import router as kitchen_router
from app.pos.loyalty import router as loyalty_router
from app.pos.production import router as production_router
from app.pos.promotions import router as promotions_router
from app.pos.purchases import router as purchases_router
from app.pos.recipes import router as recipes_router
from app.pos.rewards import router as rewards_router
from app.pos.router import router as pos_router
from app.pos.stock import router as stock_router
from app.pos.stock_count import router as stock_count_router
from app.pos.tickets import router as tickets_router
from app.pos.transfers import router as transfers_router
from app.quotes.router import public_quotes_router
from app.quotes.router import router as quotes_router
from app.reports.morning import router as morning_router
from app.reports.router import router as reports_router
from app.storefront.bookings import merchant_bookings_router, public_bookings_router
from app.storefront.customer_portal import router as customer_portal_router
from app.storefront.orders import router as storefront_orders_router
from app.storefront.pay_at_table import router as pay_at_table_router
from app.storefront.router import manifest_router
from app.storefront.router import router as storefront_router
from app.support.router import router as support_router
from app.tenancy.router import router as tenancy_router
from app.zatca.router import router as zatca_router

health_router = APIRouter(prefix="/api/v1")


@health_router.get("/health", dependencies=[Depends(public())])
def health() -> dict[str, str]:
    return {"status": "ok", "message": message("OK")}


@health_router.get("/dev/sms/{phone}", dependencies=[Depends(public())])
async def dev_sms(phone: str, request: Request) -> dict[str, str]:
    """Local development inbox for OTP messages. Not found in any other environment."""
    settings: Settings = request.app.state.settings
    redis: Redis | None = request.app.state.redis
    if settings.env != "dev" or redis is None:
        raise AppError("NOT_FOUND", status_code=404)
    value = await redis.get(f"dev:sms:{phone}")
    if value is None:
        raise AppError("NOT_FOUND", status_code=404)
    return {"message": value.decode() if isinstance(value, bytes) else str(value)}


def create_app(
    settings: Settings | None = None,
    engine: AsyncEngine | None = None,
    sms: SmsSender | None = None,
    limiter: RateLimiter | None = None,
    ai_provider: LLMProvider | None = None,
) -> FastAPI:
    """Build the app. Tests inject their own engine/SMS/limiter; production builds them
    from environment settings at startup."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        conf = settings or Settings()  # type: ignore[call-arg]  # read from env
        own_engine = engine is None
        db = engine or create_async_engine(conf.database_url, pool_pre_ping=True)
        redis = None if (limiter and sms) else Redis.from_url(conf.redis_url)
        app.state.settings = conf
        app.state.engine = db
        app.state.sessionmaker = async_sessionmaker(db, expire_on_commit=False)
        app.state.redis = redis
        app.state.ai_provider = ai_provider if ai_provider is not None else get_provider()
        app.state.ai_store = RedisAiStore(redis) if redis is not None else MemoryAiStore()
        # Files: S3 (SeaweedFS in Compose) when configured; memory in tests.
        app.state.storage = (
            S3Storage(conf.s3_endpoint, conf.s3_access_key, conf.s3_secret_key, conf.s3_bucket)
            if conf.s3_endpoint and conf.env != "test"
            else MemoryStorage()
        )
        if sms is not None:
            app.state.sms = sms
        elif conf.env == "prod":
            app.state.sms = DisabledSms()
        elif conf.env == "dev" and redis is not None:
            app.state.sms = DevInboxSms(redis)
        else:
            app.state.sms = LogSms()
        app.state.limiter = limiter or RedisRateLimiter(redis)  # type: ignore[arg-type]
        try:
            yield
        finally:
            if redis is not None:
                await redis.aclose()
            if own_engine:
                await db.dispose()

    is_prod = (settings.env if settings is not None else os.environ.get("ENV")) == "prod"
    app = FastAPI(
        title="riwaq-api",
        docs_url=None if is_prod else "/api/docs",
        openapi_url=None if is_prod else "/api/openapi.json",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def _security_headers(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    install_error_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(tenancy_router)
    app.include_router(catalog_tools_router)
    app.include_router(config_router)
    app.include_router(pos_router)
    app.include_router(tickets_router)
    app.include_router(kitchen_router)
    app.include_router(stock_count_router)
    app.include_router(recipes_router)
    app.include_router(production_router)
    app.include_router(purchases_router)
    app.include_router(transfers_router)
    app.include_router(loyalty_router)
    app.include_router(rewards_router)
    app.include_router(gift_cards_router)
    app.include_router(coupons_router)
    app.include_router(promotions_router)
    app.include_router(stock_router)
    app.include_router(zatca_router)
    app.include_router(ai_router)
    app.include_router(reports_router)
    app.include_router(morning_router)
    app.include_router(branding_router)
    app.include_router(coredata_router)
    app.include_router(expenses_router)
    app.include_router(quotes_router)
    app.include_router(public_quotes_router)
    app.include_router(media_router)
    app.include_router(storefront_router)
    app.include_router(manifest_router)
    app.include_router(storefront_orders_router)
    app.include_router(pay_at_table_router)
    app.include_router(public_bookings_router)
    app.include_router(merchant_bookings_router)
    app.include_router(customer_portal_router)
    app.include_router(marketing_router)
    app.include_router(admin_router)
    app.include_router(support_router)
    app.include_router(billing_router)
    app.include_router(devices_router)
    return app


app = create_app()
