"""M13.5 Part A: Online Reservations («الحجز أونلاين», PRD 13.7, 13.8).

Double booking is prevented at the database level via `online_bookings_no_overlap`
(`btree_gist` exclusion constraint on `(tenant_id, kind, resource_key, during)`).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.templates import profile
from app.core import audit
from app.core.deps import TenantContext, UserDb, limiter_of, public, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES
from app.core.ratelimit import enforce
from app.core.types import Phone
from app.storefront.router import clean_text, resolve_public_tenant

public_bookings_router = APIRouter(prefix="/api/v1/public/s", tags=["storefront-bookings"])
merchant_bookings_router = APIRouter(prefix="/api/v1/storefront", tags=["storefront-bookings"])

Manager = Annotated[TenantContext, Depends(require("orders.manage"))]
RIYADH = ZoneInfo("Asia/Riyadh")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


class BookingIn(BaseModel):
    kind: Literal["table", "service"]
    resource_key: str = Field(min_length=1, max_length=80)
    service_name: str | None = Field(default=None, max_length=120)
    party_size: int | None = Field(default=None, ge=1, le=30)
    starts_at: datetime
    duration_minutes: int | None = Field(default=None, ge=15, le=240)
    guest_name: str = Field(min_length=1, max_length=120)
    guest_phone: Phone
    notes: str = Field(default="", max_length=240)


class CancelBookingIn(BaseModel):
    phone: Phone


class BookingPatchIn(BaseModel):
    status: Literal["confirmed", "seated", "completed", "cancelled", "no_show"]


def _booking_dict(row: Any, include_guest: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(row.id),
        "code": row.code,
        "kind": row.kind,
        "resource_key": row.resource_key,
        "resource_label": row.resource_label,
        "service_name": row.service_name,
        "party_size": row.party_size,
        "starts_at": row.starts_at.astimezone(RIYADH).isoformat(),
        "duration_minutes": int(row.duration_minutes),
        "status": row.status,
        "notes": row.notes,
        "created_at": row.created_at.isoformat(),
    }
    if include_guest:
        out["guest_name"] = row.guest_name
        out["guest_phone"] = row.guest_phone
    return out


async def _options_for_tenant(
    db: AsyncSession, tenant: Any, settings: dict[str, Any]
) -> dict[str, Any]:
    prof = profile(str(tenant.business_type))
    has_tables = bool(prof.get("tables"))
    kind: Literal["table", "service"] = "table" if has_tables else "service"
    resources: list[dict[str, Any]] = []
    services: list[dict[str, Any]] = []

    if has_tables:
        trows = (
            await db.execute(
                text(
                    "select id, name, seats from dining_tables "
                    "where deleted_at is null order by sort, name"
                )
            )
        ).all()
        resources = [
            {"key": str(r.id), "label": clean_text(str(r.name)), "seats": int(r.seats)}
            for r in trows
        ]
    else:
        srows = (
            await db.execute(
                text(
                    "select id, name, price from products "
                    "where deleted_at is null and available = true order by sort, name"
                )
            )
        ).all()
        services = [
            {"id": str(r.id), "name": clean_text(str(r.name)), "price": int(r.price)} for r in srows
        ]
        resources = [
            {"key": "chair_1", "label": "مقدّم الخدمة 1"},
            {"key": "chair_2", "label": "مقدّم الخدمة 2"},
        ]

    return {
        "bookings_enabled": bool(settings["bookings_enabled"]),
        "kind": kind,
        "slot_minutes": int(settings["booking_slot_minutes"]),
        "advance_days": int(settings["booking_advance_days"]),
        "opens": settings["opens"],
        "closes": settings["closes"],
        "shop_name": clean_text(str(tenant.name)),
        "resources": resources,
        "services": services,
    }


@public_bookings_router.get("/{slug}/bookings/options", dependencies=[Depends(public())])
async def get_booking_options(slug: str, request: Request, db: UserDb) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_book_opt:{_client_ip(request)}", limit=60, window_s=60)
    _, tenant, settings = await resolve_public_tenant(db, slug)
    return await _options_for_tenant(db, tenant, settings)


@public_bookings_router.post("/{slug}/bookings", status_code=201, dependencies=[Depends(public())])
async def create_public_booking(
    slug: str, body: BookingIn, request: Request, db: UserDb
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_book:{_client_ip(request)}", limit=20, window_s=60)
    tenant_id, tenant, settings = await resolve_public_tenant(db, slug)
    if not settings["bookings_enabled"]:
        raise AppError("BOOKING_DISABLED", status_code=422)

    options = await _options_for_tenant(db, tenant, settings)
    res_map = {r["key"]: r["label"] for r in options["resources"]}
    if body.resource_key not in res_map:
        raise AppError("NOT_FOUND", status_code=404)

    guest_name = clean_text(body.guest_name)
    if not guest_name:
        raise AppError("VALIDATION_ERROR", status_code=422)

    duration = body.duration_minutes or int(settings["booking_slot_minutes"])
    starts = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=RIYADH)
    ends = starts + timedelta(minutes=duration)
    bid = uuid7()
    code = f"B-{bid.hex[-4:].upper()}"
    service_name = clean_text(body.service_name) if body.service_name else None

    try:
        await db.execute(
            text(
                """
                insert into online_bookings (
                  id, tenant_id, code, kind, resource_key, resource_label,
                  service_name, party_size, during, starts_at, duration_minutes,
                  guest_name, guest_phone, notes
                )
                values (
                  :id, :t, :code, :kind, :rk, :rl,
                  :sn, :ps, tstzrange(:s, :e, '[)'), :s, :dur,
                  :gn, :gp, :notes
                )
                """
            ),
            {
                "id": bid,
                "t": tenant_id,
                "code": code,
                "kind": body.kind,
                "rk": body.resource_key,
                "rl": res_map[body.resource_key],
                "sn": service_name,
                "ps": body.party_size,
                "s": starts,
                "e": ends,
                "dur": duration,
                "gn": guest_name,
                "gp": body.guest_phone,
                "notes": clean_text(body.notes),
            },
        )
    except IntegrityError as exc:
        if "online_bookings_no_overlap" in str(exc.orig):
            raise AppError("BOOKING_SLOT_TAKEN", status_code=409) from exc
        raise

    sms = request.app.state.sms
    when = starts.astimezone(RIYADH).strftime("%Y-%m-%d %H:%M")
    await sms.send(
        body.guest_phone,
        MESSAGES["BOOKING_SMS"].format(shop=clean_text(str(tenant.name)), code=code, when=when),
    )

    saved = (
        await db.execute(text("select * from online_bookings where id=:id"), {"id": bid})
    ).one()
    return _booking_dict(saved, include_guest=False)


@public_bookings_router.get("/{slug}/bookings/{code}", dependencies=[Depends(public())])
async def get_public_booking(
    slug: str,
    code: str,
    request: Request,
    db: UserDb,
    phone: Annotated[Phone, Query()],
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_book_get:{_client_ip(request)}", limit=60, window_s=60)
    await resolve_public_tenant(db, slug)
    row = (
        await db.execute(
            text("select * from online_bookings where code=:c and guest_phone=:p"),
            {"c": code.strip().upper(), "p": phone},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return _booking_dict(row, include_guest=False)


@public_bookings_router.post("/{slug}/bookings/{code}/cancel", dependencies=[Depends(public())])
async def cancel_public_booking(
    slug: str, code: str, body: CancelBookingIn, request: Request, db: UserDb
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_book_can:{_client_ip(request)}", limit=30, window_s=60)
    await resolve_public_tenant(db, slug)
    row = (
        await db.execute(
            text("select * from online_bookings where code=:c and guest_phone=:p"),
            {"c": code.strip().upper(), "p": body.phone},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row.status in ("completed", "cancelled"):
        raise AppError("BOOKING_CLOSED", status_code=409)
    await db.execute(
        text("update online_bookings set status='cancelled', updated_at=now() where id=:id"),
        {"id": row.id},
    )
    updated = (
        await db.execute(text("select * from online_bookings where id=:id"), {"id": row.id})
    ).one()
    return _booking_dict(updated, include_guest=False)


@merchant_bookings_router.get("/bookings")
async def list_merchant_bookings(ctx: Manager) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(
            text("select * from online_bookings order by starts_at desc limit 100")
        )
    ).all()
    return {"items": [_booking_dict(r, include_guest=True) for r in rows]}


@merchant_bookings_router.patch("/bookings/{booking_id}")
async def update_merchant_booking(
    booking_id: uuid.UUID, body: BookingPatchIn, ctx: Manager
) -> dict[str, Any]:
    row = (
        await ctx.db.execute(text("select * from online_bookings where id=:id"), {"id": booking_id})
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    await ctx.db.execute(
        text("update online_bookings set status=:s, updated_at=now() where id=:id"),
        {"s": body.status, "id": booking_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="online_booking.status",
        entity="online_booking",
        entity_id=booking_id,
        after={"status": body.status},
    )
    updated = (
        await ctx.db.execute(text("select * from online_bookings where id=:id"), {"id": booking_id})
    ).one()
    return _booking_dict(updated, include_guest=True)
