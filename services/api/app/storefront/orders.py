"""M13.3 «الطلب أونلاين» (PRD 13.7, 13.3, 18.2 path 18):
- Public order placement (`pickup` / `table`, pay on receipt) with DB pricing, automatic
  promotions, idempotency, rate limiting, and HTML sanitization.
- Guest order tracking by order number (no login, no customer PII exposed).
- Merchant order management (`orders.manage`): list, accept (with prep time), reject (with
  reason), and advance status (`accepted -> preparing -> ready -> completed`).
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, UserDb, limiter_of, public, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.ratelimit import enforce
from app.core.types import Phone
from app.pos.money import Line, compute_line
from app.pos.promotions import fits, line_off, running
from app.storefront.prayer import active_prayer_pause
from app.storefront.router import clean_text, operating_status, resolve_public_tenant

router = APIRouter(prefix="/api/v1/storefront", tags=["storefront-orders"])

Manager = Annotated[TenantContext, Depends(require("orders.manage"))]
RIYADH = ZoneInfo("Asia/Riyadh")


class OnlineOrderItemIn(BaseModel):
    product_id: uuid.UUID
    qty: int = Field(ge=1, le=99)
    note: str = Field(default="", max_length=120)


class OnlineOrderIn(BaseModel):
    fulfillment: Literal["pickup", "table", "delivery", "curbside"]
    table_id: uuid.UUID | None = None
    delivery_zone_id: uuid.UUID | None = None
    delivery_address: str = Field(default="", max_length=300)
    car_plate: str = Field(default="", max_length=30)
    car_color: str = Field(default="", max_length=30)
    customer_name: str = Field(min_length=1, max_length=120)
    customer_phone: Phone
    note: str = Field(default="", max_length=240)
    idempotency_key: str = Field(min_length=1, max_length=120)
    items: list[OnlineOrderItemIn] = Field(min_length=1, max_length=50)


class AcceptOrderIn(BaseModel):
    prep_minutes: int = Field(default=15, ge=1, le=180)


class RejectOrderIn(BaseModel):
    reason: str = Field(default="", max_length=200)


class StatusOrderIn(BaseModel):
    status: Literal["preparing", "ready", "completed"]


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def _load_items(db: AsyncSession, order_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            text(
                "select product_id, product_name, qty, unit_price, net, vat, gross, note "
                "from online_order_items where online_order_id=:o"
            ),
            {"o": order_id},
        )
    ).all()
    return [
        {
            "product_id": str(r.product_id),
            "name": r.product_name,
            "qty": int(r.qty),
            "unit_price": int(r.unit_price),
            "net": int(r.net),
            "vat": int(r.vat),
            "gross": int(r.gross),
            "note": r.note,
        }
        for r in rows
    ]


def _public_order_dict(row: Any, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "order_number": int(row.order_number),
        "status": str(row.status),
        "fulfillment": str(row.fulfillment),
        "table_name": row.table_name,
        "delivery_zone_name": getattr(row, "delivery_zone_name", None),
        "delivery_address": getattr(row, "delivery_address", ""),
        "delivery_fee_halalas": int(getattr(row, "delivery_fee_halalas", 0) or 0),
        "car_plate": getattr(row, "car_plate", ""),
        "car_color": getattr(row, "car_color", ""),
        "prep_minutes": row.prep_minutes,
        "reject_reason": row.reject_reason,
        "note": row.note,
        "net": int(row.net),
        "vat": int(row.vat),
        "gross": int(row.gross),
        "items": items,
        "created_at": row.created_at.isoformat(),
    }


def _merchant_order_dict(row: Any, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        **_public_order_dict(row, items),
        "customer_name": row.customer_name,
        "customer_phone": row.customer_phone,
    }


@router.post("/public/{slug}/orders", status_code=201, dependencies=[Depends(public())])
async def create_public_order(
    slug: str,
    body: OnlineOrderIn,
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_order:{_client_ip(request)}", limit=20, window_s=60)
    tenant_id, tenant, settings = await resolve_public_tenant(db, slug)
    if settings["prayer_pause_enabled"]:
        paused, prayer_name, reopens = active_prayer_pause(
            settings["prayer_city"], settings["prayer_pause_minutes"]
        )
        if paused and prayer_name and reopens:
            raise AppError("PRAYER_PAUSED", status_code=409, prayer=prayer_name, reopens=reopens)
    eff_opens = (
        settings["ramadan_opens"]
        if settings["ramadan_mode_enabled"] and settings["ramadan_opens"]
        else settings["opens"]
    )
    eff_closes = (
        settings["ramadan_closes"]
        if settings["ramadan_mode_enabled"] and settings["ramadan_closes"]
        else settings["closes"]
    )
    _, accepting = operating_status(eff_opens, eff_closes, settings["cutoff_minutes"])
    if not accepting:
        raise AppError("STOREFRONT_CLOSED", status_code=422)

    existing = (
        await db.execute(
            text("select * from online_orders where idempotency_key=:k"),
            {"k": body.idempotency_key},
        )
    ).first()
    if existing is not None:
        return _public_order_dict(existing, await _load_items(db, uuid.UUID(str(existing.id))))

    customer_name = clean_text(body.customer_name)
    if not customer_name:
        raise AppError("VALIDATION_ERROR", status_code=422)
    order_note = clean_text(body.note)

    table_name: str | None = None
    table_id: uuid.UUID | None = None
    if body.fulfillment == "table":
        if body.table_id is None:
            raise AppError("VALIDATION_ERROR", status_code=422)
        trow = (
            await db.execute(
                text("select id, name from dining_tables where id=:id and deleted_at is null"),
                {"id": body.table_id},
            )
        ).first()
        if trow is None:
            raise AppError("NOT_FOUND", status_code=404)
        table_id = uuid.UUID(str(trow.id))
        table_name = clean_text(str(trow.name))

    delivery_zone_id: uuid.UUID | None = None
    delivery_zone_name: str | None = None
    delivery_address = ""
    delivery_fee_halalas = 0
    min_order_halalas = 0
    car_plate = ""
    car_color = ""

    if body.fulfillment == "delivery":
        if body.delivery_zone_id is None:
            raise AppError("DELIVERY_ZONE_INVALID", status_code=422)
        zrow = (
            await db.execute(
                text(
                    "select id, name, fee_halalas, min_order_halalas from delivery_zones "
                    "where id=:id and active = true"
                ),
                {"id": body.delivery_zone_id},
            )
        ).first()
        if zrow is None:
            raise AppError("DELIVERY_ZONE_INVALID", status_code=422)
        delivery_address = clean_text(body.delivery_address)
        if len(delivery_address) < 3:
            raise AppError("VALIDATION_ERROR", status_code=422)
        delivery_zone_id = uuid.UUID(str(zrow.id))
        delivery_zone_name = clean_text(str(zrow.name))
        delivery_fee_halalas = int(zrow.fee_halalas)
        min_order_halalas = int(zrow.min_order_halalas)

    if body.fulfillment == "curbside":
        if not settings["curbside_enabled"]:
            raise AppError("CURBSIDE_DISABLED", status_code=422)
        car_plate = clean_text(body.car_plate)
        car_color = clean_text(body.car_color)
        if not car_plate or not car_color:
            raise AppError("CAR_DETAILS_REQUIRED", status_code=422)

    tenant_settings = (
        tenant.settings
        if isinstance(tenant.settings, dict)
        else json.loads(tenant.settings or "{}")
    )
    inclusive = bool(tenant_settings.get("prices_include_vat", True))
    promos = (
        await db.execute(
            text("select * from promotions where active = true order by created_at desc")
        )
    ).all()
    now_riyadh = datetime.now(UTC).astimezone(RIYADH)

    computed_items: list[dict[str, Any]] = []
    total_net = 0
    total_vat = 0
    total_gross = 0
    for item in body.items:
        prod = (
            await db.execute(
                text(
                    "select id, category_id, name, price, tax_bp, available "
                    "from products where id=:id and deleted_at is null"
                ),
                {"id": item.product_id},
            )
        ).first()
        if prod is None or not prod.available:
            raise AppError("PRODUCT_UNAVAILABLE", status_code=422)
        qty_milli = item.qty * 1000
        line_dict = {"unit_price": int(prod.price), "qty_milli": qty_milli, "discount": 0}
        discount = max(
            (line_off(p, line_dict) for p in promos if fits(p, prod) and running(p, now_riyadh)),
            default=0,
        )
        res = compute_line(
            Line(
                unit_price=int(prod.price),
                qty_milli=qty_milli,
                tax_bp=int(prod.tax_bp),
                discount=discount,
            ),
            inclusive=inclusive,
        )
        total_net += res.net
        total_vat += res.vat
        total_gross += res.gross
        computed_items.append(
            {
                "id": uuid7(),
                "product_id": prod.id,
                "product_name": clean_text(str(prod.name)),
                "qty": item.qty,
                "unit_price": int(prod.price),
                "tax_bp": int(prod.tax_bp),
                "discount": discount,
                "net": res.net,
                "vat": res.vat,
                "gross": res.gross,
                "note": clean_text(item.note),
            }
        )

    if body.fulfillment == "delivery" and total_gross < min_order_halalas:
        raise AppError(
            "DELIVERY_MIN_ORDER",
            status_code=422,
            amount=f"{min_order_halalas / 100:.2f} ر.س",
        )
    total_gross += delivery_fee_halalas

    await db.execute(
        text("select pg_advisory_xact_lock(hashtext(:k))"),
        {"k": f"online_order:{tenant_id}"},
    )
    next_num = int(
        (
            await db.execute(text("select coalesce(max(order_number), 0) + 1 from online_orders"))
        ).scalar_one()
    )

    order_id = uuid7()
    await db.execute(
        text(
            """
            insert into online_orders (
              id, tenant_id, order_number, fulfillment, table_id, table_name,
              delivery_zone_id, delivery_zone_name, delivery_address, delivery_fee_halalas,
              car_plate, car_color,
              customer_name, customer_phone, note, status,
              net, vat, gross, idempotency_key
            )
            values (
              :id, :t, :num, :ful, :tid, :tn,
              :dzid, :dzn, :daddr, :dfee,
              :cplate, :ccolor,
              :cn, :cp, :note, 'new',
              :net, :vat, :gross, :ik
            )
            """
        ),
        {
            "id": order_id,
            "t": tenant_id,
            "num": next_num,
            "ful": body.fulfillment,
            "tid": table_id,
            "tn": table_name,
            "dzid": delivery_zone_id,
            "dzn": delivery_zone_name,
            "daddr": delivery_address,
            "dfee": delivery_fee_halalas,
            "cplate": car_plate,
            "ccolor": car_color,
            "cn": customer_name,
            "cp": body.customer_phone,
            "note": order_note,
            "net": total_net,
            "vat": total_vat,
            "gross": total_gross,
            "ik": body.idempotency_key,
        },
    )
    for ci in computed_items:
        await db.execute(
            text(
                """
                insert into online_order_items (
                  id, tenant_id, online_order_id, product_id, product_name,
                  qty, unit_price, tax_bp, discount, net, vat, gross, note
                )
                values (
                  :id, :t, :oid, :product_id, :product_name,
                  :qty, :unit_price, :tax_bp, :discount, :net, :vat, :gross, :note
                )
                """
            ),
            {"t": tenant_id, "oid": order_id, **ci},
        )
    saved = (
        await db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).one()
    return _public_order_dict(saved, await _load_items(db, order_id))


@router.get("/public/{slug}/orders/{order_number}", dependencies=[Depends(public())])
async def track_public_order(
    slug: str,
    order_number: int,
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_track:{_client_ip(request)}", limit=60, window_s=60)
    await resolve_public_tenant(db, slug)
    row = (
        await db.execute(
            text("select * from online_orders where order_number=:n"),
            {"n": order_number},
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return _public_order_dict(row, await _load_items(db, uuid.UUID(str(row.id))))


@router.get("/orders")
async def list_online_orders(ctx: Manager) -> dict[str, Any]:
    rows = (
        await ctx.db.execute(text("select * from online_orders order by created_at desc limit 100"))
    ).all()
    items = [_merchant_order_dict(r, await _load_items(ctx.db, uuid.UUID(str(r.id)))) for r in rows]
    return {"items": items}


@router.post("/orders/{order_id}/accept")
async def accept_online_order(
    order_id: uuid.UUID, body: AcceptOrderIn, ctx: Manager
) -> dict[str, Any]:
    row = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row.status != "new":
        raise AppError("ONLINE_ORDER_CLOSED", status_code=409)
    await ctx.db.execute(
        text(
            "update online_orders set status='accepted', prep_minutes=:pm, updated_at=now() "
            "where id=:id"
        ),
        {"pm": body.prep_minutes, "id": order_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="online_order.accepted",
        entity="online_order",
        entity_id=order_id,
        after={"prep_minutes": body.prep_minutes},
    )
    updated = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).one()
    return _merchant_order_dict(updated, await _load_items(ctx.db, order_id))


@router.post("/orders/{order_id}/reject")
async def reject_online_order(
    order_id: uuid.UUID, body: RejectOrderIn, ctx: Manager
) -> dict[str, Any]:
    reason = clean_text(body.reason)
    if not reason:
        raise AppError("REJECT_REASON_REQUIRED", status_code=422)
    row = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row.status not in ("new", "accepted"):
        raise AppError("ONLINE_ORDER_CLOSED", status_code=409)
    await ctx.db.execute(
        text(
            "update online_orders set status='rejected', reject_reason=:r, updated_at=now() "
            "where id=:id"
        ),
        {"r": reason, "id": order_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="online_order.rejected",
        entity="online_order",
        entity_id=order_id,
        after={"reason": reason},
    )
    updated = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).one()
    return _merchant_order_dict(updated, await _load_items(ctx.db, order_id))


ALLOWED_NEXT: dict[str, str] = {
    "accepted": "preparing",
    "preparing": "ready",
    "ready": "completed",
}


@router.post("/orders/{order_id}/status")
async def advance_online_order(
    order_id: uuid.UUID, body: StatusOrderIn, ctx: Manager
) -> dict[str, Any]:
    row = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    expected_next = ALLOWED_NEXT.get(str(row.status))
    if expected_next != body.status:
        raise AppError("ONLINE_ORDER_CLOSED", status_code=409)
    await ctx.db.execute(
        text("update online_orders set status=:s, updated_at=now() where id=:id"),
        {"s": body.status, "id": order_id},
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="online_order.status",
        entity="online_order",
        entity_id=order_id,
        after={"status": body.status},
    )
    updated = (
        await ctx.db.execute(text("select * from online_orders where id=:id"), {"id": order_id})
    ).one()
    return _merchant_order_dict(updated, await _load_items(ctx.db, order_id))
