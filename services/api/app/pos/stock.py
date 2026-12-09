"""Stock screen (M11.1, PRD 13.5 «المخزون»). Every movement is a ledger row: a receipt from a
supplier, a manual adjustment with its reason, or a sale. The balance is their sum. Each product
may carry its own low-stock level (otherwise the shop-wide default). A sale may take the balance
below zero: the shop sells what is on the shelf, and the screen shows it."""

from __future__ import annotations

import re
import uuid
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES
from app.pos.recipes import fefo
from app.pos.router import _get_product, resolve_branch
from app.reports.service import LOW_STOCK_MILLI, riyadh_today

router = APIRouter(prefix="/api/v1", tags=["stock"])

Viewer = Annotated[TenantContext, Depends(require("inventory.view"))]
Editor = Annotated[TenantContext, Depends(require("inventory.edit"))]

MAX_QTY = 100_000_000  # 100,000 units in thousandths
REASON = {"receive": "purchase", "adjust": "adjust", "waste": "waste"}
MAX_COST = 100_000_000  # 1,000,000 riyals


class MoveIn(BaseModel):
    product_id: uuid.UUID
    kind: Literal["receive", "adjust", "waste"]
    qty_milli: int = Field(ge=-MAX_QTY, le=MAX_QTY)
    reason: str | None = Field(default=None, max_length=200)
    branch_id: uuid.UUID | None = None
    # M11.9: a receipt with an expiry date opens a batch.
    expires_on: date | None = None
    lot: str | None = Field(default=None, max_length=40)


class LevelIn(BaseModel):
    """Only the fields sent change: the low level (null = the shop default) and the cost."""

    low_stock_milli: int | None = Field(default=None, ge=0, le=MAX_QTY)
    cost: int | None = Field(default=None, ge=0, le=MAX_COST)


@router.get("/stock")
async def stock_list(ctx: Viewer, branch_id: uuid.UUID | None = None) -> dict[str, Any]:
    branch = await resolve_branch(ctx, branch_id)
    rows = await ctx.db.execute(
        text(
            "select p.id, p.name, p.kind = 'weighed' as by_weight, p.low_stock_milli, p.cost, "
            "coalesce(sum(l.qty_milli), 0) as qty, "
            "coalesce(bool_or(l.qty_milli > 0), false) as received, "
            "(select min(b.expires_on) from stock_batches b where b.product_id = p.id "
            "  and b.branch_id = :b and (select coalesce(sum(x.qty_milli), 0) from stock_ledger x "
            "  where x.batch_id = b.id) > 0) as next_expiry from products p "
            "left join stock_ledger l on l.product_id = p.id and l.branch_id = :b "
            "where p.deleted_at is null and p.track_stock and p.kind <> 'service' "
            "group by p.id order by p.name"
        ),
        {"b": branch},
    )
    items = []
    for r in rows:
        qty = int(r.qty)
        level = LOW_STOCK_MILLI if r.low_stock_milli is None else int(r.low_stock_milli)
        items.append(
            {
                "product_id": str(r.id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": qty,
                "low_stock_milli": r.low_stock_milli,
                "cost": r.cost,
                "level_milli": level,
                # Same rule as the home report: no warning before anything was received.
                "low": bool(r.received) and qty <= level,
                "negative": qty < 0,
                "next_expiry": None if r.next_expiry is None else r.next_expiry.isoformat(),
            }
        )
    return {"branch_id": str(branch), "default_level_milli": LOW_STOCK_MILLI, "items": items}


@router.post("/stock/moves", status_code=201)
async def stock_move(body: MoveIn, ctx: Editor) -> dict[str, Any]:
    product = await _get_product(ctx.db, body.product_id)  # 404 for another shop (RLS)
    if not product.track_stock or product.kind == "service":
        raise AppError("STOCK_NOT_TRACKED", status_code=422)
    note = (body.reason or "").strip() or None
    if body.kind == "receive" and body.qty_milli <= 0:
        raise AppError("STOCK_QTY_POSITIVE", status_code=422)
    if body.kind == "waste":
        if body.qty_milli <= 0:
            raise AppError("STOCK_QTY_POSITIVE", status_code=422)
        if note is None:
            raise AppError("WASTE_REASON_REQUIRED", status_code=422)
    if body.kind == "adjust":
        if body.qty_milli == 0:
            raise AppError("STOCK_QTY_ZERO", status_code=422)
        if note is None:
            raise AppError("STOCK_REASON_REQUIRED", status_code=422)
    if product.kind != "weighed" and body.qty_milli % 1000:
        raise AppError("WHOLE_PIECES", status_code=422)
    branch = await resolve_branch(ctx, body.branch_id)
    move_id = uuid7()
    batch_id = None
    if body.kind == "receive" and body.expires_on is not None:
        if body.expires_on < riyadh_today():
            raise AppError("BATCH_EXPIRED", status_code=422)
        batch_id = uuid7()
        await ctx.db.execute(
            text(
                "insert into stock_batches (id, tenant_id, branch_id, product_id, expires_on, "
                "lot, created_by) values (:id, :t, :b, :p, :e, :lot, :u)"
            ),
            {
                "id": batch_id,
                "t": ctx.principal.tenant_id,
                "b": branch,
                "p": body.product_id,
                "e": body.expires_on,
                "lot": (body.lot or "").strip() or None,
                "u": ctx.principal.user_id,
            },
        )
    qty = -body.qty_milli if body.kind == "waste" else body.qty_milli
    # 2026-12-09: goods going out leave from their batches (waste clears expired ones first);
    # every part of one move shares ref_id = the move id, so the waste log shows it once.
    parts = (
        [(batch_id, qty)]
        if qty > 0
        else await fefo(ctx.db, branch, body.product_id, qty, waste=body.kind == "waste")
    )
    for i, (part_batch, part) in enumerate(parts):
        await ctx.db.execute(
            text(
                "insert into stock_ledger (id, tenant_id, branch_id, product_id, qty_milli, "
                "reason, note, unit_cost, batch_id, ref_id, created_by) "
                "values (:id, :t, :b, :p, :q, :r, :n, :c, :batch, :ref, :u)"
            ),
            {
                "id": move_id if i == 0 else uuid7(),
                "t": ctx.principal.tenant_id,
                "b": branch,
                "p": body.product_id,
                "q": part,
                "r": REASON[body.kind],
                "n": note,
                "c": product.cost,
                "batch": part_batch,
                "ref": move_id,
                "u": ctx.principal.user_id,
            },
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action=f"stock.{body.kind}",
        entity="product",
        entity_id=body.product_id,
        after=body.model_dump(mode="json"),
    )
    return {"id": str(move_id)}


@router.patch("/stock/{product_id}")
async def stock_level(product_id: uuid.UUID, body: LevelIn, ctx: Editor) -> dict[str, Any]:
    await _get_product(ctx.db, product_id)
    sent = body.model_dump(include=body.model_fields_set & {"low_stock_milli", "cost"})
    if sent:
        await ctx.db.execute(
            text(
                "update products set "
                "low_stock_milli = case when :set_low then :low else low_stock_milli end, "
                "cost = case when :set_cost then :cost else cost end, updated_at=now() "
                "where id=:id"
            ),
            {
                "set_low": "low_stock_milli" in sent,
                "low": body.low_stock_milli,
                "set_cost": "cost" in sent,
                "cost": body.cost,
                "id": product_id,
            },
        )
        await audit.record(
            ctx.db,
            tenant_id=ctx.principal.tenant_id,
            actor=ctx.principal.user_id,
            action="stock.level",
            entity="product",
            entity_id=product_id,
            after=sent,
        )
    return {"product_id": str(product_id), **sent}


@router.get("/stock/waste")
async def waste_log(ctx: Viewer, days: int = 30) -> dict[str, Any]:
    """Waste of the last days, newest first, valued at the cost it had when recorded."""
    days = max(1, min(days, 366))
    rows = await ctx.db.execute(
        text(
            "select coalesce(l.ref_id, l.id) as id, p.name, p.kind = 'weighed' as by_weight, "
            "-sum(l.qty_milli) as qty, l.note, l.unit_cost, l.created_at "
            "from stock_ledger l join products p on p.id = l.product_id "
            "where l.reason = 'waste' and l.created_at >= now() - make_interval(days => :d) "
            "group by coalesce(l.ref_id, l.id), p.name, p.kind, l.note, l.unit_cost, l.created_at "
            "order by l.created_at desc, 1 desc limit 200"
        ),
        {"d": days},
    )
    items = []
    total = 0
    without = 0
    for r in rows:
        value = None if r.unit_cost is None else round(int(r.qty) * int(r.unit_cost) / 1000)
        if value is None:
            without += 1
        else:
            total += value
        items.append(
            {
                "id": str(r.id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": int(r.qty),
                "reason": r.note,
                "value": value,
                "at": r.created_at.isoformat(),
            }
        )
    return {"days": days, "items": items, "total_value": total, "without_cost": without}


# ------------------------------------------------------------------ reorder (M11.8)


def whatsapp_number(phone: str | None) -> str | None:
    """Saudi mobile «05xxxxxxxx» (or already «9665…») as wa.me wants it; anything else: none."""
    digits = re.sub(r"\D", "", phone or "")
    if re.fullmatch(r"05\d{8}", digits):
        return "966" + digits[1:]
    if re.fullmatch(r"9665\d{8}", digits):
        return digits
    return None


def _qty_text(milli: int, by_weight: bool) -> str:
    return f"{milli / 1000:.3f}" if by_weight else str(milli // 1000)


@router.get("/stock/reorder")
async def reorder(
    ctx: Viewer, days: int = 14, cover: int = 7, branch_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """Suggested = max(average daily sale x days to cover, low level) - in stock, for products
    ever stocked, grouped by the supplier they were last bought from."""
    days = max(1, min(days, 90))
    cover = max(1, min(cover, 60))
    branch = await resolve_branch(ctx, branch_id)
    rows = await ctx.db.execute(
        text(
            "with bal as (select product_id, sum(qty_milli) as qty, bool_or(qty_milli > 0) as got "
            "  from stock_ledger where branch_id = :b group by product_id), "
            "sold as (select product_id, -sum(qty_milli) as sold from stock_ledger "
            "  where branch_id = :b and reason = 'sale' "
            "  and created_at >= now() - make_interval(days => :d) group by product_id), "
            "last as (select distinct on (l.product_id) l.product_id, o.supplier_id "
            "  from purchase_lines l join purchase_orders o on o.id = l.order_id "
            "  where o.status <> 'cancelled' order by l.product_id, o.created_at desc) "
            "select p.id, p.name, p.kind = 'weighed' as by_weight, p.low_stock_milli, "
            "coalesce(bal.qty, 0) as qty, coalesce(sold.sold, 0) as sold, "
            "s.id as supplier_id, s.name as supplier, s.phone "
            "from products p left join bal on bal.product_id = p.id "
            "left join sold on sold.product_id = p.id "
            "left join last on last.product_id = p.id "
            "left join suppliers s on s.id = last.supplier_id "
            "where p.deleted_at is null and p.track_stock and p.kind <> 'service' "
            "and (coalesce(bal.got, false) or coalesce(sold.sold, 0) > 0) "
            "order by p.name"
        ),
        {"b": branch, "d": days},
    )
    groups: dict[Any, dict[str, Any]] = {}
    for r in rows:
        avg = round(int(r.sold) / days)
        level = LOW_STOCK_MILLI if r.low_stock_milli is None else int(r.low_stock_milli)
        need = max(avg * cover, level) - int(r.qty)
        if not r.by_weight:
            need = -(-need // 1000) * 1000  # whole pieces, rounded up
        if need <= 0:
            continue
        group = groups.setdefault(
            r.supplier_id,
            {
                "supplier_id": None if r.supplier_id is None else str(r.supplier_id),
                "supplier": r.supplier,
                "phone": r.phone,
                "items": [],
            },
        )
        group["items"].append(
            {
                "product_id": str(r.id),
                "name": r.name,
                "by_weight": bool(r.by_weight),
                "qty_milli": int(r.qty),
                "avg_daily_milli": avg,
                "suggested_milli": need,
            }
        )
    shop = (
        await ctx.db.execute(
            text("select name from tenants where id=:t"), {"t": ctx.principal.tenant_id}
        )
    ).scalar()
    result = []
    for key, group in sorted(
        groups.items(), key=lambda kv: (kv[0] is None, kv[1]["supplier"] or "")
    ):
        number = whatsapp_number(group["phone"]) if key is not None else None
        url = None
        if number:
            lines = "\n".join(
                MESSAGES["REORDER_LINE_KILOS" if i["by_weight"] else "REORDER_LINE"].format(
                    name=i["name"], qty=_qty_text(i["suggested_milli"], i["by_weight"])
                )
                for i in group["items"]
            )
            body = MESSAGES["REORDER_WHATSAPP"].format(lines=lines, shop=shop or "")
            url = f"https://wa.me/{number}?text={quote(body)}"
        result.append({**group, "whatsapp_url": url})
    return {"days": days, "cover": cover, "groups": result}


@router.get("/stock/{product_id}/batches")
async def product_batches(
    product_id: uuid.UUID, ctx: Viewer, branch_id: uuid.UUID | None = None
) -> dict[str, Any]:
    """M11.9: the product's batches in the branch, earliest expiry first, with what is left."""
    await _get_product(ctx.db, product_id)  # 404 for another shop (RLS)
    branch = await resolve_branch(ctx, branch_id)
    today = riyadh_today()
    rows = await ctx.db.execute(
        text(
            "select b.id, b.lot, b.expires_on, coalesce(sum(l.qty_milli), 0) as left_milli "
            "from stock_batches b left join stock_ledger l on l.batch_id = b.id "
            "where b.product_id = :p and b.branch_id = :b "
            "group by b.id order by b.expires_on, b.created_at"
        ),
        {"p": product_id, "b": branch},
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "lot": r.lot,
                "expires_on": r.expires_on.isoformat(),
                "remaining_milli": int(r.left_milli),
                "days_left": (r.expires_on - today).days,
                "expired": r.expires_on < today,
            }
            for r in rows
        ]
    }
