"""Cashier (PRD 13.2), catalog basics (13.5), shifts and cash drawer, receipts, refunds.

Prices always come from the database, never from the client. Every sale is idempotent on
its key. Invoices and credit notes are append-only (enforced by grants); a refund issues
a credit note that references the original invoice (PRD 14.2)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config_engine.board import part_amount
from app.config_engine.router import published_config
from app.config_engine.templates import is_service, template_catalog
from app.config_engine.validate import live
from app.core import audit
from app.core.deps import TenantContext, can, member, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import MESSAGES
from app.pos import coupons, gift_cards, promotions
from app.pos.loyalty import after_refund, after_sale, check_points_payment
from app.pos.money import Line, compute_line
from app.pos.recipes import move_stock
from app.pos.rewards import after_refund_stamps, after_sale_stamps, apply_reward
from app.zatca.service import qr_svg, sign_invoice

router = APIRouter(prefix="/api/v1", tags=["pos"])

Seller = Annotated[TenantContext, Depends(require("pos.sell"))]
Refunder = Annotated[TenantContext, Depends(require("pos.refund"))]
CatalogEditor = Annotated[TenantContext, Depends(require("catalog.edit"))]
Member = Annotated[TenantContext, Depends(member())]

Method = Literal["cash", "card", "transfer", "credit", "points", "gift_card"]


# --------------------------------------------------------------------------- schemas


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    sort: int = Field(default=0, ge=0, le=10_000)


class ProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    price: int = Field(ge=0, le=100_000_000)
    category_id: uuid.UUID | None = None
    kind: Literal["item", "service", "weighed"] = "item"
    tax_bp: int = Field(default=1500, ge=0, le=10_000)
    sku: str | None = Field(default=None, max_length=60)
    barcode: str | None = Field(default=None, max_length=60)
    track_stock: bool = True
    available: bool = True


class ProductPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    price: int | None = Field(default=None, ge=0, le=100_000_000)
    category_id: uuid.UUID | None = None
    available: bool | None = None
    barcode: str | None = Field(default=None, max_length=60)


class OpenShiftIn(BaseModel):
    opening_float: int = Field(ge=0, le=100_000_000)
    branch_id: uuid.UUID | None = None


class CashMoveIn(BaseModel):
    kind: Literal["in", "out"]
    amount: int = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=1, max_length=200)


class CloseShiftIn(BaseModel):
    # Denomination (in halalas) -> count, e.g. {"50000": 2, "500": 3}
    denominations: dict[str, int] = Field(max_length=30)
    note: str | None = Field(default=None, max_length=300)


class SaleItemIn(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=1_000_000)
    discount: int = Field(default=0, ge=0)
    unit_price: int | None = None  # ignored: prices come from the catalog
    # M12.a: the automatic promotion the till applied to this line (checked by the server).
    promotion_id: uuid.UUID | None = None


class PaymentIn(BaseModel):
    method: Method
    amount: int = Field(ge=0, le=100_000_000)
    tendered: int | None = Field(default=None, ge=0, le=100_000_000)
    # M12.3: the card that pays, for «بطاقة هدية».
    gift_card_code: str | None = Field(default=None, max_length=20)


class SaleIn(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=80)
    order_type: Literal["dine_in", "takeaway", "delivery", "drive_thru", "booking"] = "takeaway"
    branch_id: uuid.UUID | None = None
    items: list[SaleItemIn] = Field(max_length=200)
    # Up to 12: a table's bill split equally pays one share per person (M10.4).
    payments: list[PaymentIn] = Field(min_length=1, max_length=12)
    # Offline sales (PRD 15.1) carry the time they happened on the device.
    occurred_at: datetime | None = None
    # M9.2: the board item (e.g. a car) this sale pays for.
    record_id: uuid.UUID | None = None
    # M9.3: collect «العربون» or «المتبقي» of that item; the server computes the amount.
    record_part: Literal["deposit", "remaining"] | None = None
    # M9.5c: who the sale is for; required when part of it is «آجل».
    customer_id: uuid.UUID | None = None
    # M10.4: pay a table's order (its items at the prices ordered); ticket_items picks some.
    ticket_id: uuid.UUID | None = None
    ticket_items: list[uuid.UUID] | None = Field(default=None, max_length=200)
    # M12.2: use the customer's full stamp card on this sale.
    reward_id: uuid.UUID | None = None
    # M12.4: a discount code made by the owner.
    coupon_code: str | None = Field(default=None, max_length=40)


class RefundItemIn(BaseModel):
    order_item_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=1_000_000)


class RefundIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    method: Method
    items: list[RefundItemIn] = Field(min_length=1, max_length=200)


# --------------------------------------------------------------------------- helpers


async def _ticket_lines(
    ctx: TenantContext, body: SaleIn, inclusive: bool
) -> tuple[list[dict[str, Any]], list[uuid.UUID]]:
    """M10.4: the lines of a table's order still to pay, at the prices the table ordered."""
    ticket = (
        await ctx.db.execute(
            text("select id, status from tickets where id=:id for update"), {"id": body.ticket_id}
        )
    ).first()
    if ticket is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    if ticket.status != "open":
        raise AppError("ALREADY_PAID", status_code=409)
    unpaid = list(
        await ctx.db.execute(
            text(
                "select i.*, coalesce(p.track_stock and p.kind <> 'service', false) as tracked "
                "from ticket_items i left join products p on p.id = i.product_id "
                "where i.ticket_id=:t and i.paid_order_id is null order by i.round, i.id"
            ),
            {"t": body.ticket_id},
        )
    )
    if body.ticket_items is not None:
        wanted = set(body.ticket_items)
        if not wanted <= {r.id for r in unpaid}:
            raise AppError("ALREADY_PAID", status_code=409)
        unpaid = [r for r in unpaid if r.id in wanted]
    if not unpaid:
        raise AppError("ALREADY_PAID", status_code=409)
    lines: list[dict[str, Any]] = []
    for r in unpaid:
        amounts = compute_line(Line(r.unit_price, r.qty_milli, r.tax_bp), inclusive=inclusive)
        lines.append(
            {
                "product_id": str(r.product_id),
                "name": r.name,
                "unit_price": r.unit_price,
                "qty_milli": r.qty_milli,
                "tax_bp": r.tax_bp,
                "discount": 0,
                "net": amounts.net,
                "vat": amounts.vat,
                "gross": amounts.gross,
                "track_stock": bool(r.tracked),
            }
        )
    return lines, [r.id for r in unpaid]


async def _close_ticket_items(
    ctx: TenantContext, ticket_id: uuid.UUID | None, item_ids: list[uuid.UUID], order_id: uuid.UUID
) -> None:
    """Mark the paid items; when nothing is left the order closes and the table is free."""
    await ctx.db.execute(
        text("update ticket_items set paid_order_id=:o where id = any(:ids)"),
        {"o": order_id, "ids": item_ids},
    )
    left = (
        await ctx.db.execute(
            text("select count(*) from ticket_items where ticket_id=:t and paid_order_id is null"),
            {"t": ticket_id},
        )
    ).scalar_one()
    if not left:
        await ctx.db.execute(
            text("update tickets set status='paid', updated_at=now() where id=:t"),
            {"t": ticket_id},
        )


async def add_credit(
    ctx: TenantContext,
    customer_id: uuid.UUID,
    kind: Literal["sale", "payment", "refund"],
    amount: int,
    order_id: uuid.UUID | None = None,
    method: str | None = None,
) -> uuid.UUID:
    """M9.5c: one append-only credit book row (a sale adds; a payment or refund takes off)."""
    row_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into credit_ledger (id, tenant_id, customer_id, kind, amount, order_id, "
            "method, created_by) values (:id, :t, :c, :k, :a, :o, :m, :u)"
        ),
        {
            "id": row_id,
            "t": ctx.principal.tenant_id,
            "c": customer_id,
            "k": kind,
            "a": amount,
            "o": order_id,
            "m": method,
            "u": ctx.principal.user_id,
        },
    )
    return row_id


async def prices_inclusive(db: AsyncSession) -> bool:
    row = (
        await db.execute(
            text(
                "select settings from tenants where id = "
                "nullif(current_setting('app.tenant_id', true), '')::uuid"
            )
        )
    ).first()
    return bool((row.settings or {}).get("prices_include_vat", True)) if row else True


async def resolve_branch(ctx: TenantContext, requested: uuid.UUID | None) -> uuid.UUID:
    allowed = ctx.principal.branch_ids
    if requested is not None:
        if allowed and requested not in allowed:
            raise AppError("NOT_FOUND", status_code=404)
        found = (
            await ctx.db.execute(
                text("select active from branches where id=:b and deleted_at is null"),
                {"b": requested},
            )
        ).first()
        if not found:
            raise AppError("NOT_FOUND", status_code=404)
        if not found.active:  # M11.11: a stopped branch takes no sales and no transfers
            raise AppError("BRANCH_INACTIVE", status_code=422)
        return requested
    row = (
        await ctx.db.execute(
            text(
                "select id from branches where deleted_at is null and active "
                "and (cardinality(cast(:allowed as uuid[])) = 0 or id = any(cast(:allowed as "
                "uuid[]))) "
                "order by created_at limit 1"
            ),
            {"allowed": list(allowed)},
        )
    ).first()
    if row is None:
        raise AppError("NO_BRANCH", status_code=409)
    return uuid.UUID(str(row.id))


async def open_session(db: AsyncSession, branch_id: uuid.UUID) -> Any:
    return (
        await db.execute(
            text("select * from cash_sessions where branch_id=:b and status='open'"),
            {"b": branch_id},
        )
    ).first()


async def next_seq(db: AsyncSession, tenant_id: uuid.UUID, branch_id: uuid.UUID) -> int:
    row = (
        await db.execute(
            text(
                "insert into invoice_counters (tenant_id, branch_id, next_seq) values (:t, :b, 2) "
                "on conflict (tenant_id, branch_id) do update set next_seq = "
                "invoice_counters.next_seq + 1 "
                "returning next_seq - 1 as seq"
            ),
            {"t": tenant_id, "b": branch_id},
        )
    ).one()
    return int(row.seq)


async def seller_info(db: AsyncSession, branch_id: uuid.UUID) -> dict[str, Any]:
    row = (
        await db.execute(
            text(
                "select t.name, t.vat_number, t.cr_number, b.name as branch, b.address "
                "from tenants t join branches b on b.tenant_id = t.id where b.id = :b"
            ),
            {"b": branch_id},
        )
    ).one()
    return {
        "name": row.name,
        "vat_number": row.vat_number,
        "cr_number": row.cr_number,
        "branch": row.branch,
        "address": row.address,
    }


async def issue_invoice(
    ctx: TenantContext,
    *,
    branch_id: uuid.UUID,
    order_id: uuid.UUID,
    kind: str,
    lines: list[dict[str, Any]],
    net: int,
    vat: int,
    gross: int,
    master_key: str,
    payment_method: str,
    original_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> uuid.UUID:
    seq = await next_seq(ctx.db, ctx.principal.tenant_id, branch_id)
    invoice_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into invoices (id, tenant_id, branch_id, order_id, kind, seq, number, "
            "original_invoice_id, seller, lines, net, vat, gross, reason, created_by) values "
            "(:id, :t, :b, :o, :k, :seq, :num, :orig, cast(:seller as jsonb), cast(:lines as "
            "jsonb), "
            ":net, :vat, :gross, :reason, :u)"
        ),
        {
            "id": invoice_id,
            "t": ctx.principal.tenant_id,
            "b": branch_id,
            "o": order_id,
            "k": kind,
            "seq": seq,
            "num": f"{seq:06d}",
            "orig": original_id,
            "seller": json.dumps(await seller_info(ctx.db, branch_id), ensure_ascii=False),
            "lines": json.dumps(lines, ensure_ascii=False),
            "net": net,
            "vat": vat,
            "gross": gross,
            "reason": reason,
            "u": ctx.principal.user_id,
        },
    )
    row = (
        await ctx.db.execute(
            text("select issued_at, seller from invoices where id=:id"), {"id": invoice_id}
        )
    ).one()
    original_number = None
    if original_id is not None:
        original_number = (
            await ctx.db.execute(
                text("select number from invoices where id=:id"), {"id": original_id}
            )
        ).scalar()
    if row.seller.get("vat_number") and not master_key:
        raise AppError("MASTER_KEY_MISSING", status_code=500)
    # Signed in the same transaction as the sale so the device hash chain cannot fork.
    await sign_invoice(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        branch_id=branch_id,
        invoice_id=invoice_id,
        master_key=master_key,
        number=f"{seq:06d}",
        kind=kind,
        issued_at=row.issued_at,
        seller=row.seller,
        lines=lines,
        net=net,
        vat=vat,
        gross=gross,
        payment_method=payment_method,
        original_number=original_number,
        reason=reason,
    )
    return invoice_id


async def zatca_info(db: AsyncSession, invoice_id: uuid.UUID) -> dict[str, Any] | None:
    z = (
        await db.execute(
            text("select status, icv, qr from zatca_documents where invoice_id=:i"),
            {"i": invoice_id},
        )
    ).first()
    if z is None:
        return None
    return {"status": z.status, "icv": z.icv, "qr_svg": qr_svg(z.qr) if z.qr else None}


def _invoice(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "number": row.number,
        "issued_at": row.issued_at.isoformat(),
        "seller": row.seller,
        "lines": row.lines,
        "net": row.net,
        "vat": row.vat,
        "gross": row.gross,
        "original_invoice_id": str(row.original_invoice_id) if row.original_invoice_id else None,
        "reason": row.reason,
    }


async def sale_payload(db: AsyncSession, order_id: uuid.UUID) -> dict[str, Any]:
    order = (await db.execute(text("select * from orders where id=:id"), {"id": order_id})).first()
    if order is None:
        raise AppError("NOT_FOUND", status_code=404)
    items = (
        await db.execute(
            text("select * from order_items where order_id=:o order by id"), {"o": order_id}
        )
    ).all()
    pays = (
        await db.execute(
            text("select * from payments where order_id=:o order by created_at, id"),
            {"o": order_id},
        )
    ).all()
    inv = (
        await db.execute(
            text("select * from invoices where order_id=:o and kind='simplified'"), {"o": order_id}
        )
    ).first()
    out = await _sale_body(db, order, items, pays, inv)
    receipt = (await published_config(db)).receipt
    if receipt is not None and receipt.review_url:
        # M7.7b: the owner's review link as a QR on the receipt (never the e-invoice QR).
        out["review_qr_svg"] = qr_svg(receipt.review_url)
    return out


async def _sale_body(
    db: AsyncSession, order: Any, items: Any, pays: Any, inv: Any
) -> dict[str, Any]:
    return {
        "id": str(order.id),
        "status": order.status,
        "order_type": order.order_type,
        "net": order.net,
        "vat": order.vat,
        "gross": order.gross,
        "created_at": order.created_at.isoformat(),
        # M12.5: who the sale was for (the refund screen offers «نقاط» then).
        "customer_id": None if order.customer_id is None else str(order.customer_id),
        "items": [
            {
                "id": str(i.id),
                "product_id": str(i.product_id) if i.product_id else None,
                "name": i.name,
                "unit_price": i.unit_price,
                "qty_milli": i.qty_milli,
                "discount": i.discount,
                "gross": i.gross,
                "refunded_qty_milli": i.refunded_qty_milli,
            }
            for i in items
        ],
        "payments": [
            {"method": p.method, "amount": p.amount, "tendered": p.tendered, "change": p.change}
            for p in pays
        ],
        "invoice": {**_invoice(inv), "zatca": await zatca_info(db, inv.id)} if inv else None,
    }


# --------------------------------------------------------------------------- catalog


async def seed_catalog(
    db: AsyncSession, tenant_id: uuid.UUID, business_type: str, actor: uuid.UUID
) -> None:
    """Sample catalog from the template (PRD 11.1), flagged so it can be removed at once."""
    data = template_catalog(business_type)
    service = is_service(business_type)
    ids: dict[str, uuid.UUID] = {}
    for sort, cat in enumerate(data.get("categories", [])):
        ids[cat["key"]] = uuid7()
        await db.execute(
            text("insert into categories (id, tenant_id, name, sort) values (:id, :t, :n, :s)"),
            {"id": ids[cat["key"]], "t": tenant_id, "n": cat["name"], "s": sort},
        )
    for sort, p in enumerate(data.get("products", [])):
        await db.execute(
            text(
                "insert into products (id, tenant_id, category_id, name, price, tax_bp, kind, "
                "track_stock, is_sample, sort, created_by) "
                "values (:id, :t, :c, :n, :p, :tax, :k, :ts, true, :s, :u)"
            ),
            {
                "id": uuid7(),
                "t": tenant_id,
                "c": ids.get(p.get("category", "")),
                "n": p["name"],
                "p": p["price"],
                "tax": p.get("tax_bp", 1500),
                "k": "service" if service else p.get("kind", "item"),
                "ts": not service,  # services have no stock to run out of
                "s": sort,
                "u": actor,
            },
        )


def _product(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "name": row.name,
        "price": row.price,
        "tax_bp": row.tax_bp,
        "kind": row.kind,
        "category_id": str(row.category_id) if row.category_id else None,
        "sku": row.sku,
        "barcode": row.barcode,
        "available": row.available,
        "is_sample": row.is_sample,
        "image": row.attrs.get("image"),
    }


@router.get("/catalog")
async def get_catalog(ctx: Member) -> dict[str, Any]:
    cats = await ctx.db.execute(
        text("select id, name from categories where deleted_at is null order by sort, created_at")
    )
    prods = await ctx.db.execute(
        text("select * from products where deleted_at is null order by sort, created_at")
    )
    return {
        "categories": [{"id": str(c.id), "name": c.name} for c in cats],
        "products": [_product(p) for p in prods],
        "prices_include_vat": await prices_inclusive(ctx.db),
    }


@router.post("/categories", status_code=201)
async def create_category(body: CategoryIn, ctx: CatalogEditor) -> dict[str, Any]:
    cid = uuid7()
    await ctx.db.execute(
        text("insert into categories (id, tenant_id, name, sort) values (:id, :t, :n, :s)"),
        {"id": cid, "t": ctx.principal.tenant_id, "n": body.name, "s": body.sort},
    )
    return {"id": str(cid), "name": body.name}


async def _check_category(db: AsyncSession, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    found = (
        await db.execute(
            text("select 1 from categories where id=:c and deleted_at is null"), {"c": category_id}
        )
    ).first()
    if not found:
        raise AppError("NOT_FOUND", status_code=404)


async def barcode_free(
    db: AsyncSession, barcode: str | None, except_id: uuid.UUID | None = None
) -> None:
    if not barcode:
        return
    taken = (
        await db.execute(
            text(
                "select 1 from products where barcode=:b and deleted_at is null "
                "and (cast(:id as uuid) is null or id <> :id)"
            ),
            {"b": barcode, "id": except_id},
        )
    ).first()
    if taken:
        raise AppError("BARCODE_TAKEN", status_code=409)


@router.post("/products", status_code=201)
async def create_product(body: ProductIn, ctx: CatalogEditor) -> dict[str, Any]:
    await _check_category(ctx.db, body.category_id)
    await barcode_free(ctx.db, body.barcode)
    pid = uuid7()
    await ctx.db.execute(
        text(
            "insert into products (id, tenant_id, category_id, name, kind, price, tax_bp, "
            "sku, barcode, "
            "track_stock, available, created_by) values (:id, :t, :c, :n, :k, :p, :tax, "
            ":sku, :bc, :ts, "
            ":av, :u)"
        ),
        {
            "id": pid,
            "t": ctx.principal.tenant_id,
            "c": body.category_id,
            "n": body.name,
            "k": body.kind,
            "p": body.price,
            "tax": body.tax_bp,
            "sku": body.sku,
            "bc": body.barcode,
            "ts": body.track_stock,
            "av": body.available,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="product.created",
        entity="product",
        entity_id=pid,
        after=body.model_dump(mode="json"),
    )
    row = (await ctx.db.execute(text("select * from products where id=:id"), {"id": pid})).one()
    return _product(row)


async def _get_product(db: AsyncSession, product_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text("select * from products where id=:id and deleted_at is null"), {"id": product_id}
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    return row


@router.patch("/products/{product_id}")
async def update_product(
    product_id: uuid.UUID, body: ProductPatch, ctx: CatalogEditor
) -> dict[str, Any]:
    before = await _get_product(ctx.db, product_id)
    changes = body.model_dump(exclude_unset=True)
    if "category_id" in changes:
        await _check_category(ctx.db, body.category_id)
    if "barcode" in changes:
        await barcode_free(ctx.db, body.barcode, product_id)
    for column, value in changes.items():  # column names come from the schema, not the client
        await ctx.db.execute(
            text(f"update products set {column}=:v, updated_at=now() where id=:id"),  # noqa: S608
            {"v": value, "id": product_id},
        )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="product.updated",
        entity="product",
        entity_id=product_id,
        before=_product(before),
        after=body.model_dump(mode="json", exclude_unset=True),
    )
    return _product(await _get_product(ctx.db, product_id))


@router.delete("/products/{product_id}", status_code=204)
async def delete_product(product_id: uuid.UUID, ctx: CatalogEditor) -> None:
    before = await _get_product(ctx.db, product_id)
    await ctx.db.execute(
        text("update products set deleted_at=now() where id=:id"), {"id": product_id}
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="product.deleted",
        entity="product",
        entity_id=product_id,
        before=_product(before),
    )


@router.post("/products/delete-samples")
async def delete_samples(ctx: CatalogEditor) -> dict[str, Any]:
    """«حذف كل المنتجات النموذجية»: to the recycle bin; the ids let the screen offer «تراجع»."""
    rows = await ctx.db.execute(
        text(
            "update products set deleted_at=now() where is_sample and deleted_at is null "
            "returning id"
        )
    )
    ids = [str(r.id) for r in rows]
    return {"deleted": len(ids), "ids": ids}


@router.get("/products/{product_id}/stock")
async def product_stock(
    product_id: uuid.UUID, ctx: Member, branch_id: uuid.UUID | None = None
) -> dict[str, Any]:
    await _get_product(ctx.db, product_id)
    branch = await resolve_branch(ctx, branch_id)
    qty = (
        await ctx.db.execute(
            text(
                "select coalesce(sum(qty_milli), 0) from stock_ledger "
                "where product_id=:p and branch_id=:b"
            ),
            {"p": product_id, "b": branch},
        )
    ).scalar_one()
    return {"product_id": str(product_id), "branch_id": str(branch), "qty_milli": int(qty)}


# ---------------------------------------------------------------------------- shifts


def _session(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "branch_id": str(row.branch_id),
        "status": row.status,
        "opening_float": row.opening_float,
        "opened_at": row.opened_at.isoformat(),
    }


@router.get("/shifts/current")
async def current_shift(ctx: Seller, branch_id: uuid.UUID | None = None) -> dict[str, Any]:
    branch = await resolve_branch(ctx, branch_id)
    row = await open_session(ctx.db, branch)
    return {"shift": _session(row) if row else None, "branch_id": str(branch)}


@router.post("/shifts/open", status_code=201)
async def open_shift(body: OpenShiftIn, ctx: Seller) -> dict[str, Any]:
    branch = await resolve_branch(ctx, body.branch_id)
    if await open_session(ctx.db, branch):
        raise AppError("SHIFT_ALREADY_OPEN", status_code=409)
    sid = uuid7()
    await ctx.db.execute(
        text(
            "insert into cash_sessions (id, tenant_id, branch_id, opening_float, opened_by) "
            "values (:id, :t, :b, :f, :u)"
        ),
        {
            "id": sid,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "f": body.opening_float,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="shift.opened",
        entity="cash_session",
        entity_id=sid,
        after={"opening_float": body.opening_float},
    )
    return _session(
        (await ctx.db.execute(text("select * from cash_sessions where id=:id"), {"id": sid})).one()
    )


async def _session_for_update(db: AsyncSession, session_id: uuid.UUID) -> Any:
    row = (
        await db.execute(
            text("select * from cash_sessions where id=:id for update"), {"id": session_id}
        )
    ).first()
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row.status != "open":
        raise AppError("SHIFT_CLOSED", status_code=409)
    return row


@router.post("/shifts/{session_id}/cash", status_code=201)
async def cash_move(session_id: uuid.UUID, body: CashMoveIn, ctx: Seller) -> dict[str, str]:
    await _session_for_update(ctx.db, session_id)
    mid = uuid7()
    await ctx.db.execute(
        text(
            "insert into cash_movements (id, tenant_id, session_id, kind, amount, reason, "
            "created_by) values (:id, :t, :s, :k, :a, :r, :u)"
        ),
        {
            "id": mid,
            "t": ctx.principal.tenant_id,
            "s": session_id,
            "k": body.kind,
            "a": body.amount,
            "r": body.reason,
            "u": ctx.principal.user_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action=f"shift.cash_{body.kind}",
        entity="cash_session",
        entity_id=session_id,
        after=body.model_dump(),
    )
    return {"id": str(mid)}


async def shift_report(db: AsyncSession, session_id: uuid.UUID) -> dict[str, Any]:
    s = (
        await db.execute(text("select * from cash_sessions where id=:id"), {"id": session_id})
    ).first()
    if s is None:
        raise AppError("NOT_FOUND", status_code=404)
    by_method = {
        r.method: int(r.total)
        for r in await db.execute(
            text(
                "select p.method, sum(p.amount) as total from payments p "
                "join orders o on o.id = p.order_id where o.session_id=:s and not o.training "
                "group by p.method"
            ),
            {"s": session_id},
        )
    }
    refund_rows = await db.execute(
        text(
            "select coalesce(sum(amount), 0) as total from cash_movements where session_id=:s "
            "and kind='out' and reason like 'refund:%'"
        ),
        {"s": session_id},
    )
    refunds_cash = int(refund_rows.scalar_one())
    moves = {
        r.kind: int(r.total)
        for r in await db.execute(
            text(
                "select kind, sum(amount) as total from cash_movements where session_id=:s "
                "and reason not like 'refund:%' group by kind"
            ),
            {"s": session_id},
        )
    }
    counts = (
        await db.execute(
            text(
                "select count(*) as n, coalesce(sum(gross), 0) as gross from orders "
                "where session_id=:s and not training"
            ),
            {"s": session_id},
        )
    ).one()
    expected = (
        s.opening_float
        + by_method.get("cash", 0)
        + moves.get("in", 0)
        - moves.get("out", 0)
        - refunds_cash
    )
    return {
        "id": str(s.id),
        "status": s.status,
        "opening_float": s.opening_float,
        "sales_count": int(counts.n),
        "sales_gross": int(counts.gross),
        "by_method": by_method,
        "cash_in": moves.get("in", 0),
        "cash_out": moves.get("out", 0),
        "cash_refunds": refunds_cash,
        "expected_cash": expected if s.status == "open" else s.expected_cash,
        "counted_cash": s.counted_cash,
        "variance": s.variance,
        "opened_at": s.opened_at.isoformat(),
        "closed_at": s.closed_at.isoformat() if s.closed_at else None,
    }


@router.get("/shifts/{session_id}/report")
async def get_shift_report(session_id: uuid.UUID, ctx: Seller) -> dict[str, Any]:
    return await shift_report(ctx.db, session_id)


@router.post("/shifts/{session_id}/close")
async def close_shift(session_id: uuid.UUID, body: CloseShiftIn, ctx: Seller) -> dict[str, Any]:
    await _session_for_update(ctx.db, session_id)
    counted = 0
    for denom, count in body.denominations.items():
        if not denom.isdigit() or count < 0 or int(denom) <= 0 or int(denom) > 100_000:
            raise AppError("VALIDATION_ERROR", status_code=422)
        counted += int(denom) * count
    expected = (await shift_report(ctx.db, session_id))["expected_cash"]
    await ctx.db.execute(
        text(
            "update cash_sessions set status='closed', closed_by=:u, closed_at=now(), "
            "expected_cash=:e, "
            "counted_cash=:c, variance=:v, denominations=cast(:d as jsonb), note=:n where id=:id"
        ),
        {
            "u": ctx.principal.user_id,
            "e": expected,
            "c": counted,
            "v": counted - expected,
            "d": json.dumps(body.denominations),
            "n": body.note,
            "id": session_id,
        },
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="shift.closed",
        entity="cash_session",
        entity_id=session_id,
        after={"expected": expected, "counted": counted, "variance": counted - expected},
    )
    return await shift_report(ctx.db, session_id)


# ----------------------------------------------------------------------------- sales


@router.post("/sales", status_code=201)
async def create_sale(
    body: SaleIn, ctx: Seller, response: Response, request: Request
) -> dict[str, Any]:
    existing = (
        await ctx.db.execute(
            text("select id from orders where idempotency_key=:k"), {"k": body.idempotency_key}
        )
    ).first()
    if existing:  # retried request (e.g. offline sync): same result, nothing created twice
        response.status_code = 200
        return await sale_payload(ctx.db, existing.id)
    occurred = body.occurred_at
    # M7.7e: cashier module off -> no new sales. Offline sales (occurred_at set) were already
    # paid for at the counter, so they are always accepted on sync.
    if occurred is None and "pos" not in (await published_config(ctx.db)).modules:
        raise AppError("MODULE_OFF", status_code=409)
    if occurred is not None:
        now = datetime.now(UTC)
        if (
            occurred.tzinfo is None
            or occurred > now + timedelta(minutes=2)
            or occurred < now - timedelta(days=7)
        ):
            raise AppError("BAD_SALE_TIME", status_code=422)
        # Owner rule 2026-12-14: a card or a code is checked live; never on a queued sale.
        if body.coupon_code or any(p.method == "gift_card" for p in body.payments):
            raise AppError("NEEDS_CONNECTION", status_code=422)
    if body.record_part is not None and (body.record_id is None or body.items):
        raise AppError("VALIDATION_ERROR", status_code=422)
    if body.ticket_id is not None and (body.items or body.record_id is not None):
        raise AppError("VALIDATION_ERROR", status_code=422)
    if not body.items and body.record_part is None and body.ticket_id is None:
        raise AppError("EMPTY_ORDER", status_code=422)
    branch = await resolve_branch(ctx, body.branch_id)
    session = await open_session(ctx.db, branch)
    if session is None:
        raise AppError("SHIFT_REQUIRED", status_code=409)
    if any(i.discount for i in body.items) and not can(ctx.principal, "pos.discount"):
        raise AppError("PERMISSION_DENIED", status_code=403)
    if body.record_id is not None:
        # Lock the item so two cashiers cannot pay for it at the same moment.
        board_item = (
            await ctx.db.execute(
                text(
                    "select id, entity, data from records where id=:r and deleted_at is null "
                    "for update"
                ),
                {"r": body.record_id},
            )
        ).first()
        if board_item is None:  # missing, deleted, or another shop's (RLS)
            raise AppError("NOT_FOUND", status_code=404)
        paid_amount = int(
            (
                await ctx.db.execute(
                    text(
                        "select coalesce(sum(gross), 0) from orders where record_id=:r "
                        "and status <> 'refunded'"
                    ),
                    {"r": body.record_id},
                )
            ).scalar_one()
        )
        if body.record_part is None:
            if paid_amount > 0:
                raise AppError("ALREADY_PAID", status_code=409)
        else:
            config = await published_config(ctx.db)
            definition = next(
                (e for e in live(config.entities) if e.key == board_item.entity), None
            )
            if definition is None or definition.payment is None:
                raise AppError("VALIDATION_ERROR", status_code=422)
            amount = part_amount(definition, board_item.data, body.record_part, paid_amount)
            if amount is None:
                raise AppError("ALREADY_PAID", status_code=409)
            title = str(board_item.data.get(definition.title_field or "", ""))
            template = "LINE_DEPOSIT" if body.record_part == "deposit" else "LINE_REMAINING"
            part_line = compute_line(Line(amount, 1000, 1500), inclusive=True)

    inclusive = await prices_inclusive(ctx.db)
    ids = list({i.product_id for i in body.items})
    rows = {
        r.id: r
        for r in await ctx.db.execute(
            text("select * from products where id = any(:ids) and deleted_at is null"), {"ids": ids}
        )
    }
    lines: list[dict[str, Any]] = []
    if body.record_part is not None:
        # The amounts typed on the order already include VAT (what the customer was told).
        lines.append(
            {
                "product_id": None,
                "name": MESSAGES[template].format(title=title),
                "unit_price": amount,
                "qty_milli": 1000,
                "tax_bp": 1500,
                "discount": 0,
                "net": part_line.net,
                "vat": part_line.vat,
                "gross": part_line.gross,
                "track_stock": False,
            }
        )
    ticket_item_ids: list[uuid.UUID] = []
    if body.ticket_id is not None:
        ticket_lines, ticket_item_ids = await _ticket_lines(ctx, body, inclusive)
        lines.extend(ticket_lines)
    first_item = len(lines)
    for item in body.items:
        p = rows.get(item.product_id)
        if p is None or not p.available:
            raise AppError("PRODUCT_UNAVAILABLE", status_code=422)
        if p.kind != "weighed" and item.qty_milli % 1000:
            raise AppError("WHOLE_PIECES", status_code=422)  # grams only for goods sold by weight
        try:
            amounts = compute_line(
                Line(p.price, item.qty_milli, p.tax_bp, item.discount), inclusive=inclusive
            )
        except ValueError as exc:
            raise AppError("DISCOUNT_TOO_LARGE", status_code=422) from exc
        lines.append(
            {
                "product_id": str(p.id),
                "name": p.name,
                "unit_price": p.price,
                "qty_milli": item.qty_milli,
                "tax_bp": p.tax_bp,
                "discount": item.discount,
                "net": amounts.net,
                "vat": amounts.vat,
                "gross": amounts.gross,
                "track_stock": p.track_stock and p.kind != "service",
            }
        )
    # M12.2: a full stamp card makes one unit of its product free (before the totals).
    redeemed = (
        await apply_reward(ctx, body.customer_id, body.reward_id, lines, inclusive)
        if body.reward_id is not None
        else None
    )
    # M12.a: the promotion named on a line, after a free stamp-card item and before a code.
    named = [
        (item.promotion_id, rows[item.product_id], lines[first_item + i])
        for i, item in enumerate(body.items)
        if item.promotion_id is not None
    ]
    promoted = await promotions.apply(ctx, named, inclusive, occurred)
    # M12.4: the code's discount is spread over the lines (after a free stamp-card item).
    coupon = (
        await coupons.apply(ctx, body.coupon_code, lines, inclusive) if body.coupon_code else None
    )
    net, vat, gross = (sum(line[k] for line in lines) for k in ("net", "vat", "gross"))

    on_credit = sum(p.amount for p in body.payments if p.method == "credit")
    if on_credit:
        if body.customer_id is None:
            raise AppError("CUSTOMER_REQUIRED", status_code=422)
        pos = (await published_config(ctx.db)).pos
        chosen = [str(getattr(m, "value", m)) for m in (pos.payment_methods or [])] if pos else []
        if "credit" not in chosen:
            raise AppError("CREDIT_OFF", status_code=422)
    if body.customer_id is not None:
        found = (
            await ctx.db.execute(
                text("select 1 from customers where id=:c and deleted_at is null"),
                {"c": body.customer_id},
            )
        ).first()
        if found is None:  # missing, deleted, or another shop's (RLS)
            raise AppError("NOT_FOUND", status_code=404)
    if sum(p.amount for p in body.payments) != gross:
        raise AppError("PAYMENT_MISMATCH", status_code=422)
    # M12.1: «نقاط» pays part of a sale from the customer's points.
    on_points = sum(p.amount for p in body.payments if p.method == "points")
    if on_points:
        await check_points_payment(ctx, body.customer_id, on_points)
    # M12.3: «بطاقة هدية» pays part of a sale from the card's balance.
    on_cards = await gift_cards.check_gift_payments(ctx, body.payments)
    for pay in body.payments:
        if pay.method == "cash" and (pay.tendered or pay.amount) < pay.amount:
            raise AppError("CASH_TENDERED_LOW", status_code=422)

    order_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into orders (id, tenant_id, branch_id, session_id, order_type, net, vat, "
            "gross, idempotency_key, created_by, created_at, record_id, customer_id, ticket_id) "
            "values (:id, :t, :b, :s, :ot, :net, :vat, :gross, :k, :u, "
            "coalesce(cast(:at as timestamptz), now()), :rec, :cust, :tk)"
        ),
        {
            "id": order_id,
            "t": ctx.principal.tenant_id,
            "b": branch,
            "s": session.id,
            "ot": body.order_type,
            "net": net,
            "vat": vat,
            "gross": gross,
            "k": body.idempotency_key,
            "u": ctx.principal.user_id,
            "at": occurred,
            "rec": body.record_id,
            "cust": body.customer_id,
            "tk": body.ticket_id,
        },
    )
    for line in lines:
        await ctx.db.execute(
            text(
                "insert into order_items (id, tenant_id, order_id, product_id, name, "
                "unit_price, qty_milli, "
                "tax_bp, discount, net, vat, gross) values (:id, :t, :o, :p, :n, :up, :q, "
                ":tax, :d, :net, "
                ":vat, :gross)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "o": order_id,
                "p": line["product_id"],
                "n": line["name"],
                "up": line["unit_price"],
                "q": line["qty_milli"],
                "tax": line["tax_bp"],
                "d": line["discount"],
                "net": line["net"],
                "vat": line["vat"],
                "gross": line["gross"],
            },
        )
        if line["product_id"]:
            # M11.4: a dish with a recipe takes its ingredients out, not itself.
            await move_stock(
                ctx.db,
                tenant_id=ctx.principal.tenant_id,
                user_id=ctx.principal.user_id,
                branch_id=branch,
                product_id=line["product_id"],
                qty_milli=-line["qty_milli"],
                reason="sale",
                ref_id=order_id,
                tracked=bool(line["track_stock"]),
            )
    for pay in body.payments:
        change = (pay.tendered - pay.amount) if pay.method == "cash" and pay.tendered else None
        await ctx.db.execute(
            text(
                "insert into payments (id, tenant_id, order_id, method, amount, tendered, change) "
                "values (:id, :t, :o, :m, :a, :tn, :c)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "o": order_id,
                "m": pay.method,
                "a": pay.amount,
                "tn": pay.tendered,
                "c": change,
            },
        )
    if ticket_item_ids:
        await _close_ticket_items(ctx, body.ticket_id, ticket_item_ids, order_id)
    if on_credit and body.customer_id is not None:
        await add_credit(ctx, body.customer_id, "sale", on_credit, order_id=order_id)
    await after_sale(ctx, body.customer_id, order_id, gross, on_points, on_credit)
    await gift_cards.after_sale(ctx, on_cards, order_id)
    if coupon is not None:
        await coupons.record_use(ctx, coupon[0], order_id, coupon[1])
    await promotions.record_uses(ctx, promoted, order_id, offline=occurred is not None)
    await after_sale_stamps(ctx, body.customer_id, order_id, lines, redeemed)
    for line in lines:
        line.pop("track_stock")
    await issue_invoice(
        ctx,
        branch_id=branch,
        order_id=order_id,
        kind="simplified",
        lines=lines,
        net=net,
        vat=vat,
        gross=gross,
        master_key=request.app.state.settings.master_key,
        payment_method=max(body.payments, key=lambda p: p.amount).method,
    )
    return await sale_payload(ctx.db, order_id)


@router.get("/sales/{order_id}")
async def get_sale(order_id: uuid.UUID, ctx: Seller) -> dict[str, Any]:
    return await sale_payload(ctx.db, order_id)


@router.post("/sales/{order_id}/refund", status_code=201)
async def refund_sale(
    order_id: uuid.UUID, body: RefundIn, ctx: Refunder, request: Request
) -> dict[str, Any]:
    order = (
        await ctx.db.execute(text("select * from orders where id=:id for update"), {"id": order_id})
    ).first()
    if order is None:
        raise AppError("NOT_FOUND", status_code=404)
    original = (
        await ctx.db.execute(
            text("select id from invoices where order_id=:o and kind='simplified'"), {"o": order_id}
        )
    ).one()
    inclusive = await prices_inclusive(ctx.db)
    items = {
        r.id: r
        for r in await ctx.db.execute(
            text("select * from order_items where order_id=:o"), {"o": order_id}
        )
    }
    lines: list[dict[str, Any]] = []
    for req in body.items:
        it = items.get(req.order_item_id)
        if it is None:
            raise AppError("NOT_FOUND", status_code=404)
        if req.qty_milli > it.qty_milli - it.refunded_qty_milli:
            raise AppError("REFUND_TOO_MUCH", status_code=422)
        # Discount refunded in proportion to the returned quantity.
        discount = it.discount * req.qty_milli // it.qty_milli
        amounts = compute_line(
            Line(it.unit_price, req.qty_milli, it.tax_bp, discount), inclusive=inclusive
        )
        lines.append(
            {
                "order_item_id": str(it.id),
                "product_id": str(it.product_id) if it.product_id else None,
                "name": it.name,
                "unit_price": it.unit_price,
                "qty_milli": req.qty_milli,
                "tax_bp": it.tax_bp,
                "discount": discount,
                "net": amounts.net,
                "vat": amounts.vat,
                "gross": amounts.gross,
            }
        )
    net, vat, gross = (sum(line[k] for line in lines) for k in ("net", "vat", "gross"))
    session = await open_session(ctx.db, order.branch_id)
    if body.method == "cash" and session is None:
        raise AppError("SHIFT_REQUIRED", status_code=409)
    if body.method == "credit" and order.customer_id is None:
        raise AppError("CUSTOMER_REQUIRED", status_code=422)
    if body.method == "points" and order.customer_id is None:
        raise AppError("POINTS_CUSTOMER_REQUIRED", status_code=422)
    if body.method == "gift_card":  # back on the card that paid (refused if none did)
        await gift_cards.refund_to_card(ctx, order_id, gross)

    note_id = await issue_invoice(
        ctx,
        branch_id=order.branch_id,
        order_id=order_id,
        kind="credit_note",
        lines=lines,
        net=net,
        vat=vat,
        gross=gross,
        original_id=original.id,
        reason=body.reason,
        master_key=request.app.state.settings.master_key,
        payment_method=body.method,
    )
    refund_id = uuid7()
    await ctx.db.execute(
        text(
            "insert into refunds (id, tenant_id, order_id, credit_note_id, reason, net, vat, "
            "gross, created_by) "
            "values (:id, :t, :o, :n, :r, :net, :vat, :gross, :u)"
        ),
        {
            "id": refund_id,
            "t": ctx.principal.tenant_id,
            "o": order_id,
            "n": note_id,
            "r": body.reason,
            "net": net,
            "vat": vat,
            "gross": gross,
            "u": ctx.principal.user_id,
        },
    )
    for line in lines:
        await ctx.db.execute(
            text(
                "update order_items set refunded_qty_milli = refunded_qty_milli + :q where id=:id"
            ),
            {"q": line["qty_milli"], "id": line["order_item_id"]},
        )
        if line["product_id"]:
            tracked = (
                await ctx.db.execute(
                    text("select track_stock and kind <> 'service' from products where id=:p"),
                    {"p": line["product_id"]},
                )
            ).scalar()
            await move_stock(
                ctx.db,
                tenant_id=ctx.principal.tenant_id,
                user_id=ctx.principal.user_id,
                branch_id=order.branch_id,
                product_id=line["product_id"],
                qty_milli=line["qty_milli"],
                reason="refund",
                ref_id=refund_id,
                tracked=bool(tracked),
                order_id=order_id,
            )
    if body.method == "cash" and session is not None:
        await ctx.db.execute(
            text(
                "insert into cash_movements (id, tenant_id, session_id, kind, amount, "
                "reason, created_by) "
                "values (:id, :t, :s, 'out', :a, :r, :u)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "s": session.id,
                "a": gross,
                "r": f"refund:{refund_id}",
                "u": ctx.principal.user_id,
            },
        )
    if body.method == "credit":
        await add_credit(ctx, order.customer_id, "refund", gross, order_id=order_id)
    await after_refund(ctx, order.customer_id, order_id, int(order.gross), body.method, gross)
    remaining = (
        await ctx.db.execute(
            text(
                "select coalesce(sum(qty_milli - refunded_qty_milli), 0) "
                "from order_items where order_id=:o"
            ),
            {"o": order_id},
        )
    ).scalar_one()
    status = "refunded" if remaining == 0 else "partially_refunded"
    await ctx.db.execute(
        text("update orders set status=:s where id=:id"), {"s": status, "id": order_id}
    )
    # M12.5: stamps the refunded units earned come back off; a full refund returns the
    # used full card and the discount code's use.
    await after_refund_stamps(ctx, order.customer_id, order_id, status == "refunded")
    if status == "refunded":
        await coupons.release(ctx, order_id)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="sale.refunded",
        entity="order",
        entity_id=order_id,
        after={"gross": gross, "reason": body.reason},
    )
    note = (
        await ctx.db.execute(text("select * from invoices where id=:id"), {"id": note_id})
    ).one()
    return {
        "id": str(refund_id),
        "status": status,
        "credit_note": {**_invoice(note), "zatca": await zatca_info(ctx.db, note.id)},
    }
