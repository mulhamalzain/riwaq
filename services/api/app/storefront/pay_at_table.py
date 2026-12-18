"""M13.4 «الدفع على الطاولة» (PRD 13.7): public QR bill view & split/tip payment endpoints.

Security & financial invariants:
- `public()` route markers + rate limiting (`sf_bill:{ip}`, `sf_pay:{ip}`).
- Resolves tenant by `slug`, binds RLS (`SET LOCAL app.tenant_id`), verifies `table_id` belongs
  to this tenant (404 «غير موجود.» otherwise).
- Never trusts client amounts: computes subtotal, VAT, total, paid_amount, and due from DB.
- Acquires `FOR UPDATE` row lock on `tickets` to prevent double-pay races.
- Supports `all`, `items` (by unpaid `ticket_item_id`s), and `equal` (2–12 people) + optional tip.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.router import published_config
from app.core.deps import UserDb, limiter_of, public
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.ratelimit import enforce
from app.payments.adapter import get_payment_adapter
from app.pos.money import Line, compute_line, round_half_up
from app.storefront.router import DEFAULT_BRAND_COLOR, clean_text, resolve_public_tenant

router = APIRouter(prefix="/api/v1/public/s", tags=["pay-at-table"])
RIYADH = ZoneInfo("Asia/Riyadh")
MAX_TIP_HALALAS = 100_000


class PayAtTableIn(BaseModel):
    mode: Literal["all", "items", "equal"] = "all"
    item_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    people: int = Field(default=2, ge=2, le=12)
    tip_halalas: int = Field(default=0, ge=0, le=MAX_TIP_HALALAS)
    idempotency_key: str = Field(min_length=1, max_length=120)
    payment_token: str | None = Field(default=None, max_length=120)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def _compute_bill(
    db: AsyncSession, table_id: uuid.UUID, inclusive: bool, lock_ticket: bool = False
) -> tuple[Any, Any, list[dict[str, Any]], int, int, int]:
    trow = (
        await db.execute(
            text("select id, name from dining_tables where id=:id and deleted_at is null"),
            {"id": table_id},
        )
    ).first()
    if trow is None:
        raise AppError("NOT_FOUND", status_code=404)

    q = (
        "select * from tickets where table_id=:tid and status='open' "
        "order by created_at desc limit 1"
    )
    if lock_ticket:
        q += " for update"
    ticket = (await db.execute(text(q), {"tid": table_id})).first()
    if ticket is None:
        return trow, None, [], 0, 0, 0

    rows = (
        await db.execute(
            text(
                "select id, name, unit_price, qty_milli, tax_bp, paid_order_id "
                "from ticket_items where ticket_id=:t order by round, id"
            ),
            {"t": ticket.id},
        )
    ).all()

    items: list[dict[str, Any]] = []
    total_net = 0
    total_vat = 0
    total_gross = 0
    unpaid_items_gross = 0
    for r in rows:
        res = compute_line(Line(r.unit_price, r.qty_milli, r.tax_bp), inclusive=inclusive)
        total_net += res.net
        total_vat += res.vat
        total_gross += res.gross
        is_paid = r.paid_order_id is not None
        if not is_paid:
            unpaid_items_gross += res.gross
        items.append(
            {
                "id": str(r.id),
                "name": clean_text(str(r.name)),
                "qty_milli": int(r.qty_milli),
                "unit_price": int(r.unit_price),
                "net": res.net,
                "vat": res.vat,
                "gross": res.gross,
                "paid": is_paid,
            }
        )

    partial_qr = int(
        (
            await db.execute(
                text(
                    "select coalesce(sum(amount_halalas), 0) from table_payments "
                    "where ticket_id=:t and mode <> 'items'"
                ),
                {"t": ticket.id},
            )
        ).scalar_one()
    )
    due = max(0, unpaid_items_gross - partial_qr)
    paid_amount = max(0, total_gross - due)
    return trow, ticket, items, total_gross, paid_amount, due


def _receipt_payload(row: Any, table_name: str, remaining_due: int, closed: bool) -> dict[str, Any]:
    local_time = row.created_at.astimezone(RIYADH).isoformat()
    return {
        "payment_id": str(row.id),
        "receipt_number": row.receipt_number,
        "table_name": table_name,
        "amount_halalas": int(row.amount_halalas),
        "tip_halalas": int(row.tip_halalas),
        "total_paid_halalas": int(row.total_paid_halalas),
        "remaining_due": remaining_due,
        "ticket_closed": closed,
        "provider": row.provider,
        "created_at": local_time,
    }


@router.get("/{slug}/tables/{table_id}/bill", dependencies=[Depends(public())])
async def get_table_bill(
    slug: str,
    table_id: uuid.UUID,
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_bill:{_client_ip(request)}", limit=90, window_s=60)
    _, tenant, settings = await resolve_public_tenant(db, slug)
    cfg = await published_config(db)
    brand_color = (
        cfg.storefront.brand_color
        if cfg.storefront and cfg.storefront.brand_color
        else DEFAULT_BRAND_COLOR
    )
    tenant_settings = (
        tenant.settings
        if isinstance(tenant.settings, dict)
        else json.loads(tenant.settings or "{}")
    )
    inclusive = bool(tenant_settings.get("prices_include_vat", True))

    trow, ticket, items, total, paid_amount, due = await _compute_bill(db, table_id, inclusive)
    if ticket is None:
        return {
            "has_open_bill": False,
            "table_id": str(trow.id),
            "table_name": clean_text(str(trow.name)),
            "items": [],
            "subtotal": 0,
            "vat": 0,
            "total": 0,
            "paid_amount": 0,
            "due": 0,
            "eastern_digits": settings["eastern_digits"],
            "brand_color": brand_color,
        }

    subtotal = sum(i["net"] for i in items)
    vat = sum(i["vat"] for i in items)
    return {
        "has_open_bill": True,
        "table_id": str(trow.id),
        "table_name": clean_text(str(trow.name)),
        "ticket_number": int(ticket.number),
        "items": items,
        "subtotal": subtotal,
        "vat": vat,
        "total": total,
        "paid_amount": paid_amount,
        "due": due,
        "eastern_digits": settings["eastern_digits"],
        "brand_color": brand_color,
    }


@router.post("/{slug}/tables/{table_id}/pay", status_code=201, dependencies=[Depends(public())])
async def pay_at_table(
    slug: str,
    table_id: uuid.UUID,
    body: PayAtTableIn,
    request: Request,
    db: UserDb,
) -> dict[str, Any]:
    await enforce(limiter_of(request), f"sf_pay:{_client_ip(request)}", limit=30, window_s=60)
    tenant_id, tenant, _ = await resolve_public_tenant(db, slug)
    tenant_settings = (
        tenant.settings
        if isinstance(tenant.settings, dict)
        else json.loads(tenant.settings or "{}")
    )
    inclusive = bool(tenant_settings.get("prices_include_vat", True))

    existing = (
        await db.execute(
            text("select * from table_payments where idempotency_key=:k"),
            {"k": body.idempotency_key},
        )
    ).first()
    if existing is not None:
        tname = (
            await db.execute(text("select name from dining_tables where id=:id"), {"id": table_id})
        ).scalar_one()
        _, ticket_now, _, _, _, due_now = await _compute_bill(db, table_id, inclusive)
        return _receipt_payload(
            existing,
            clean_text(str(tname)),
            due_now,
            ticket_now is None,
        )

    trow, ticket, items, total, _, due = await _compute_bill(
        db, table_id, inclusive, lock_ticket=True
    )
    if ticket is None or due <= 0:
        raise AppError("ALREADY_PAID", status_code=409)

    selected_item_ids: list[uuid.UUID] = []
    if body.mode == "all":
        amount = due
    elif body.mode == "items":
        if not body.item_ids:
            raise AppError("VALIDATION_ERROR", status_code=422)
        by_id = {uuid.UUID(i["id"]): i for i in items}
        amount = 0
        for iid in body.item_ids:
            item = by_id.get(iid)
            if item is None:
                raise AppError("NOT_FOUND", status_code=404)
            if item["paid"]:
                raise AppError("ALREADY_PAID", status_code=409)
            amount += int(item["gross"])
            selected_item_ids.append(iid)
        amount = min(amount, due)
        if amount <= 0:
            raise AppError("ALREADY_PAID", status_code=409)
    else:
        unpaid_total = sum(int(i["gross"]) for i in items if not i["paid"])
        share = round_half_up(unpaid_total, body.people)
        amount = min(due, max(1, share))

    if body.tip_halalas > MAX_TIP_HALALAS:
        raise AppError("TIP_TOO_LARGE", status_code=422)

    total_paid = amount + body.tip_halalas
    adapter = get_payment_adapter()
    intent = await adapter.create_intent(total_paid, "SAR", body.idempotency_key)
    result = await adapter.confirm_payment(intent.intent_id, body.payment_token)
    if not result.ok:
        raise AppError("PAYMENT_FAILED", status_code=402)

    payment_id = uuid7()
    receipt_number = f"T-{int(ticket.number)}-{payment_id.hex[-4:].upper()}"
    await db.execute(
        text(
            """
            insert into table_payments (
              id, tenant_id, ticket_id, table_id, mode,
              amount_halalas, tip_halalas, total_paid_halalas,
              provider, provider_ref, receipt_number, idempotency_key
            )
            values (:id, :t, :tk, :tb, :m, :amt, :tip, :tot, :prov, :ref, :rcpt, :ik)
            """
        ),
        {
            "id": payment_id,
            "t": tenant_id,
            "tk": ticket.id,
            "tb": table_id,
            "m": body.mode,
            "amt": amount,
            "tip": body.tip_halalas,
            "tot": total_paid,
            "prov": result.provider,
            "ref": result.ref,
            "rcpt": receipt_number,
            "ik": body.idempotency_key,
        },
    )

    if body.mode == "items" and selected_item_ids:
        await db.execute(
            text("update ticket_items set paid_order_id=:pid where id = any(:ids)"),
            {"pid": payment_id, "ids": selected_item_ids},
        )

    remaining_due = max(0, due - amount)
    closed = remaining_due == 0
    if closed:
        await db.execute(
            text(
                "update ticket_items set paid_order_id=:pid "
                "where ticket_id=:tk and paid_order_id is null"
            ),
            {"pid": payment_id, "tk": ticket.id},
        )
        await db.execute(
            text("update tickets set status='paid', updated_at=now() where id=:tk"),
            {"tk": ticket.id},
        )

    saved = (
        await db.execute(text("select * from table_payments where id=:id"), {"id": payment_id})
    ).one()
    return _receipt_payload(saved, clean_text(str(trow.name)), remaining_due, closed)
