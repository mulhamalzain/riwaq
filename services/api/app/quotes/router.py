"""Quotes CRUD, Arabic RTL PDF, public /public/q/{token}, and 0-halala convert to order+invoice
(M14.5, PRD 13.9)."""

from __future__ import annotations

import secrets
import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.audit import record as record_audit
from app.core.deps import TenantContext, public, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.money import Line, compute_line
from app.pos.router import (
    issue_invoice,
    open_session,
    prices_inclusive,
    resolve_branch,
    sale_payload,
)
from app.reports.export import export_pdf
from app.reports.service import riyadh_today

router = APIRouter(prefix="/api/v1/quotes", tags=["quotes"])
public_quotes_router = APIRouter(prefix="/api/v1/public/q", tags=["quotes-public"])

ManageOrders = Annotated[TenantContext, Depends(require("orders.manage"))]
Seller = Annotated[TenantContext, Depends(require("pos.sell"))]


class QuoteItemIn(BaseModel):
    product_id: uuid.UUID | None = None
    name: str | None = Field(default=None, max_length=160)
    qty_milli: int = Field(gt=0, le=1_000_000_000)
    unit_price_halalas: int | None = Field(default=None, ge=0, le=1_000_000_000)
    tax_bp: int = Field(default=1500, ge=0, le=10000)


class QuoteCreate(BaseModel):
    branch_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    customer_name: str = Field(min_length=1, max_length=120)
    customer_phone: str = Field(default="", max_length=20)
    valid_until: date
    notes: str = Field(default="", max_length=300)
    items: list[QuoteItemIn] = Field(min_length=1, max_length=100)


class QuotePatch(BaseModel):
    status: Literal["draft", "sent", "rejected", "expired"] | None = None
    valid_until: date | None = None
    notes: str | None = Field(default=None, max_length=300)


class QuoteConvertIn(BaseModel):
    payment_method: Literal["cash", "card", "transfer"] = "transfer"
    branch_id: uuid.UUID | None = None


class PublicRespondIn(BaseModel):
    decision: Literal["accept", "reject"]


def _sar(halalas: int) -> str:
    return f"{halalas / 100:.2f}"


async def _fetch_quote_with_items(
    ctx_db: Any, quote_id: uuid.UUID, tid: uuid.UUID
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    row = (
        (
            await ctx_db.execute(
                text(
                    """
                select id, branch_id, quote_number, public_token, customer_id,
                       customer_name, customer_phone, status, valid_until,
                       subtotal_halalas, vat_halalas, gross_halalas, notes,
                       converted_order_id, created_at
                from quotes
                where id = :id and tenant_id = :tid
                """
                ),
                {"id": quote_id, "tid": tid},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    items = (
        (
            await ctx_db.execute(
                text(
                    """
                select id, product_id, name, qty_milli, unit_price_halalas, tax_bp,
                       net_halalas, vat_halalas, gross_halalas
                from quote_items
                where quote_id = :qid and tenant_id = :tid
                order by id
                """
                ),
                {"qid": quote_id, "tid": tid},
            )
        )
        .mappings()
        .all()
    )
    q_dict = {
        "id": str(row["id"]),
        "branch_id": str(row["branch_id"]) if row["branch_id"] else None,
        "quote_number": row["quote_number"],
        "public_token": row["public_token"],
        "customer_id": str(row["customer_id"]) if row["customer_id"] else None,
        "customer_name": row["customer_name"],
        "customer_phone": row["customer_phone"],
        "status": row["status"],
        "valid_until": row["valid_until"].isoformat(),
        "subtotal_halalas": int(row["subtotal_halalas"]),
        "vat_halalas": int(row["vat_halalas"]),
        "gross_halalas": int(row["gross_halalas"]),
        "notes": row["notes"],
        "converted_order_id": str(row["converted_order_id"]) if row["converted_order_id"] else None,
        "created_at": row["created_at"].isoformat(),
    }
    item_list = [
        {
            "id": str(i["id"]),
            "product_id": str(i["product_id"]) if i["product_id"] else None,
            "name": i["name"],
            "qty_milli": int(i["qty_milli"]),
            "unit_price_halalas": int(i["unit_price_halalas"]),
            "tax_bp": int(i["tax_bp"]),
            "net_halalas": int(i["net_halalas"]),
            "vat_halalas": int(i["vat_halalas"]),
            "gross_halalas": int(i["gross_halalas"]),
        }
        for i in items
    ]
    return q_dict, item_list


@router.get("")
async def list_quotes(ctx: ManageOrders) -> dict[str, Any]:
    rows = (
        (
            await ctx.db.execute(
                text(
                    """
                select id, quote_number, public_token, customer_name, customer_phone,
                       status, valid_until, subtotal_halalas, vat_halalas, gross_halalas,
                       converted_order_id, notes, created_at
                from quotes
                where tenant_id = :tid
                order by created_at desc
                limit 200
                """
                ),
                {"tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .all()
    )
    return {
        "items": [
            {
                "id": str(r["id"]),
                "quote_number": r["quote_number"],
                "public_token": r["public_token"],
                "customer_name": r["customer_name"],
                "customer_phone": r["customer_phone"],
                "status": r["status"],
                "valid_until": r["valid_until"].isoformat(),
                "subtotal_halalas": int(r["subtotal_halalas"]),
                "vat_halalas": int(r["vat_halalas"]),
                "gross_halalas": int(r["gross_halalas"]),
                "converted_order_id": str(r["converted_order_id"])
                if r["converted_order_id"]
                else None,
                "notes": r["notes"],
                "created_at": r["created_at"].isoformat(),
            }
            for r in rows
        ]
    }


@router.post("", status_code=201)
async def create_quote(body: QuoteCreate, ctx: ManageOrders) -> dict[str, Any]:
    if not body.items:
        raise AppError("QUOTE_EMPTY", status_code=422)

    inclusive = await prices_inclusive(ctx.db)
    branch = await resolve_branch(ctx, body.branch_id) if body.branch_id else None

    computed_lines: list[dict[str, Any]] = []
    for item in body.items:
        name = (item.name or "").strip()
        unit_price = item.unit_price_halalas
        tax_bp = item.tax_bp
        if item.product_id is not None:
            p_row = (
                (
                    await ctx.db.execute(
                        text(
                            "select name, price, tax_bp from products "
                            "where id = :pid and tenant_id = :tid and deleted_at is null"
                        ),
                        {"pid": item.product_id, "tid": ctx.principal.tenant_id},
                    )
                )
                .mappings()
                .first()
            )
            if p_row is None:
                raise AppError("NOT_FOUND", status_code=404)
            if not name:
                name = str(p_row["name"])
            if unit_price is None:
                unit_price = int(p_row["price"])
            tax_bp = int(p_row["tax_bp"])
        if not name or unit_price is None:
            raise AppError("VALIDATION_ERROR", status_code=422)
        amounts = compute_line(
            Line(
                unit_price=unit_price,
                qty_milli=item.qty_milli,
                tax_bp=tax_bp,
                discount=0,
            ),
            inclusive=inclusive,
        )
        computed_lines.append(
            {
                "id": uuid7(),
                "product_id": item.product_id,
                "name": name,
                "qty_milli": item.qty_milli,
                "unit_price_halalas": unit_price,
                "tax_bp": tax_bp,
                "net_halalas": amounts.net,
                "vat_halalas": amounts.vat,
                "gross_halalas": amounts.gross,
            }
        )

    subtotal = sum(x["net_halalas"] for x in computed_lines)
    vat = sum(x["vat_halalas"] for x in computed_lines)
    gross = sum(x["gross_halalas"] for x in computed_lines)

    seq_row = (
        await ctx.db.execute(
            text("select count(*) + 1 as nxt from quotes where tenant_id = :tid"),
            {"tid": ctx.principal.tenant_id},
        )
    ).one()
    quote_number = f"Q-{int(seq_row.nxt):04d}"
    quote_id = uuid7()
    token = secrets.token_urlsafe(18)

    await ctx.db.execute(
        text(
            """
            insert into quotes (
              id, tenant_id, branch_id, quote_number, public_token, customer_id,
              customer_name, customer_phone, status, valid_until,
              subtotal_halalas, vat_halalas, gross_halalas, notes, created_by
            )
            values (
              :id, :tid, :bid, :qnum, :tok, :cid, :cname, :cphone, 'draft', :valid_until,
              :sub, :vat, :gross, :notes, :uid
            )
            """
        ),
        {
            "id": quote_id,
            "tid": ctx.principal.tenant_id,
            "bid": branch,
            "qnum": quote_number,
            "tok": token,
            "cid": body.customer_id,
            "cname": body.customer_name.strip(),
            "cphone": body.customer_phone.strip(),
            "valid_until": body.valid_until,
            "sub": subtotal,
            "vat": vat,
            "gross": gross,
            "notes": body.notes.strip(),
            "uid": ctx.principal.user_id,
        },
    )

    for ln in computed_lines:
        await ctx.db.execute(
            text(
                """
                insert into quote_items (
                  id, tenant_id, quote_id, product_id, name, qty_milli,
                  unit_price_halalas, tax_bp, net_halalas, vat_halalas, gross_halalas
                )
                values (
                  :id, :tid, :qid, :pid, :name, :qty, :price, :tax, :net, :vat, :gross
                )
                """
            ),
            {
                "id": ln["id"],
                "tid": ctx.principal.tenant_id,
                "qid": quote_id,
                "pid": ln["product_id"],
                "name": ln["name"],
                "qty": ln["qty_milli"],
                "price": ln["unit_price_halalas"],
                "tax": ln["tax_bp"],
                "net": ln["net_halalas"],
                "vat": ln["vat_halalas"],
                "gross": ln["gross_halalas"],
            },
        )

    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="quote.created",
        entity="quote",
        entity_id=quote_id,
        after={"quote_number": quote_number, "gross_halalas": gross},
    )
    q_dict, item_list = await _fetch_quote_with_items(ctx.db, quote_id, ctx.principal.tenant_id)
    return {**q_dict, "items": item_list}


@router.get("/{quote_id}")
async def get_quote(quote_id: uuid.UUID, ctx: ManageOrders) -> dict[str, Any]:
    q_dict, item_list = await _fetch_quote_with_items(ctx.db, quote_id, ctx.principal.tenant_id)
    return {**q_dict, "items": item_list}


@router.patch("/{quote_id}")
async def patch_quote(quote_id: uuid.UUID, body: QuotePatch, ctx: ManageOrders) -> dict[str, Any]:
    row = (
        (
            await ctx.db.execute(
                text(
                    "select status, valid_until, notes from quotes "
                    "where id = :id and tenant_id = :tid for update"
                ),
                {"id": quote_id, "tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row["status"] == "converted":
        raise AppError("QUOTE_ALREADY_CONVERTED", status_code=409)

    await ctx.db.execute(
        text(
            """
            update quotes
            set status = coalesce(:status, status),
                valid_until = coalesce(:valid_until, valid_until),
                notes = coalesce(:notes, notes),
                updated_at = now()
            where id = :id and tenant_id = :tid
            """
        ),
        {
            "id": quote_id,
            "tid": ctx.principal.tenant_id,
            "status": body.status,
            "valid_until": body.valid_until,
            "notes": body.notes.strip() if body.notes is not None else None,
        },
    )
    q_dict, item_list = await _fetch_quote_with_items(ctx.db, quote_id, ctx.principal.tenant_id)
    return {**q_dict, "items": item_list}


@router.get("/{quote_id}/pdf")
async def quote_pdf(quote_id: uuid.UUID, ctx: ManageOrders) -> Response:
    q_dict, item_list = await _fetch_quote_with_items(ctx.db, quote_id, ctx.principal.tenant_id)
    summary = [
        f"العميل: {q_dict['customer_name']}",
        f"صالح حتى: {q_dict['valid_until']}",
        f"الإجمالي شامل الضريبة: {_sar(q_dict['gross_halalas'])} ر.س",
    ]
    headers = ["الصنف", "الكمية", "السعر (ر.س)", "الضريبة (ر.س)", "الإجمالي (ر.س)"]
    rows = [
        [
            str(i["name"]),
            f"{i['qty_milli'] / 1000:.2f}",
            _sar(i["unit_price_halalas"]),
            _sar(i["vat_halalas"]),
            _sar(i["gross_halalas"]),
        ]
        for i in item_list
    ]
    pdf_bytes = export_pdf(
        f"عرض سعر {q_dict['quote_number']}",
        q_dict["notes"],
        headers,
        rows,
        summary,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="quote-{q_dict["quote_number"]}.pdf"'
        },
    )


@router.post("/{quote_id}/convert", status_code=201)
async def convert_quote(
    quote_id: uuid.UUID, body: QuoteConvertIn, ctx: Seller, request: Request
) -> dict[str, Any]:
    row = (
        (
            await ctx.db.execute(
                text(
                    """
                select id, branch_id, quote_number, customer_id, status,
                       subtotal_halalas, vat_halalas, gross_halalas
                from quotes
                where id = :id and tenant_id = :tid
                for update
                """
                ),
                {"id": quote_id, "tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .first()
    )
    if row is None:
        raise AppError("NOT_FOUND", status_code=404)
    if row["status"] == "converted":
        raise AppError("QUOTE_ALREADY_CONVERTED", status_code=409)
    if row["status"] != "accepted":
        raise AppError("QUOTE_NOT_ACCEPTED", status_code=422)

    branch = await resolve_branch(ctx, body.branch_id or row["branch_id"])
    session = await open_session(ctx.db, branch)
    session_id = session.id

    q_items = (
        (
            await ctx.db.execute(
                text(
                    """
                select product_id, name, qty_milli, unit_price_halalas, tax_bp,
                       net_halalas, vat_halalas, gross_halalas
                from quote_items
                where quote_id = :qid and tenant_id = :tid
                order by id
                """
                ),
                {"qid": quote_id, "tid": ctx.principal.tenant_id},
            )
        )
        .mappings()
        .all()
    )

    net = int(row["subtotal_halalas"])
    vat = int(row["vat_halalas"])
    gross = int(row["gross_halalas"])
    order_id = uuid7()

    await ctx.db.execute(
        text(
            """
            insert into orders (
              id, tenant_id, branch_id, session_id, order_type,
              net, vat, gross, idempotency_key, created_by, customer_id
            )
            values (
              :id, :tid, :bid, :sid, 'takeaway', :net, :vat, :gross, :ikey, :uid, :cid
            )
            """
        ),
        {
            "id": order_id,
            "tid": ctx.principal.tenant_id,
            "bid": branch,
            "sid": session_id,
            "net": net,
            "vat": vat,
            "gross": gross,
            "ikey": f"quote-{quote_id}",
            "uid": ctx.principal.user_id,
            "cid": row["customer_id"],
        },
    )

    invoice_lines: list[dict[str, Any]] = []
    for it in q_items:
        await ctx.db.execute(
            text(
                """
                insert into order_items (
                  id, tenant_id, order_id, product_id, name,
                  unit_price, qty_milli, tax_bp, discount, net, vat, gross
                )
                values (
                  :id, :tid, :oid, :pid, :name, :price, :qty, :tax, 0, :net, :vat, :gross
                )
                """
            ),
            {
                "id": uuid7(),
                "tid": ctx.principal.tenant_id,
                "oid": order_id,
                "pid": it["product_id"],
                "name": it["name"],
                "price": int(it["unit_price_halalas"]),
                "qty": int(it["qty_milli"]),
                "tax": int(it["tax_bp"]),
                "net": int(it["net_halalas"]),
                "vat": int(it["vat_halalas"]),
                "gross": int(it["gross_halalas"]),
            },
        )
        invoice_lines.append(
            {
                "name": it["name"],
                "qty_milli": int(it["qty_milli"]),
                "unit_price": int(it["unit_price_halalas"]),
                "tax_bp": int(it["tax_bp"]),
                "net": int(it["net_halalas"]),
                "vat": int(it["vat_halalas"]),
                "gross": int(it["gross_halalas"]),
            }
        )

    await ctx.db.execute(
        text(
            "insert into payments (id, tenant_id, order_id, method, amount) "
            "values (:id, :tid, :oid, :method, :amount)"
        ),
        {
            "id": uuid7(),
            "tid": ctx.principal.tenant_id,
            "oid": order_id,
            "method": body.payment_method,
            "amount": gross,
        },
    )

    settings = request.app.state.settings
    await issue_invoice(
        ctx,
        branch_id=branch,
        order_id=order_id,
        kind="simplified",
        lines=invoice_lines,
        net=net,
        vat=vat,
        gross=gross,
        master_key=settings.master_key,
        payment_method=body.payment_method,
    )

    await ctx.db.execute(
        text(
            "update quotes set status = 'converted', converted_order_id = :oid, "
            "updated_at = now() where id = :qid and tenant_id = :tid"
        ),
        {"oid": order_id, "qid": quote_id, "tid": ctx.principal.tenant_id},
    )
    await record_audit(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="quote.converted",
        entity="quote",
        entity_id=quote_id,
        after={"order_id": str(order_id), "gross_halalas": gross},
    )

    q_dict, item_list = await _fetch_quote_with_items(ctx.db, quote_id, ctx.principal.tenant_id)
    order_out = await sale_payload(ctx.db, order_id)
    return {"quote": {**q_dict, "items": item_list}, "order": order_out}


@public_quotes_router.get("/{token}")
async def public_get_quote(
    token: str,
    request: Request,
    _: None = Depends(public()),
) -> dict[str, Any]:
    async with request.app.state.sessionmaker() as db:
        async with db.begin():
            found = (
                await db.execute(
                    text("select tenant_id, quote_id, shop_name from resolve_quote_by_token(:t)"),
                    {"t": token},
                )
            ).first()
            if found is None:
                raise AppError("NOT_FOUND", status_code=404)
            t_row = (
                await db.execute(
                    text("select status, deleted_at from tenants where id = :tid"),
                    {"tid": found.tenant_id},
                )
            ).first()
            if t_row is None or t_row.status != "active" or t_row.deleted_at is not None:
                raise AppError("NOT_FOUND", status_code=404)

            await db.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(found.tenant_id)},
            )
            q_dict, item_list = await _fetch_quote_with_items(db, found.quote_id, found.tenant_id)

    return {
        "shop_name": str(found.shop_name),
        "quote_number": q_dict["quote_number"],
        "customer_name": q_dict["customer_name"],
        "status": q_dict["status"],
        "valid_until": q_dict["valid_until"],
        "subtotal_halalas": q_dict["subtotal_halalas"],
        "vat_halalas": q_dict["vat_halalas"],
        "gross_halalas": q_dict["gross_halalas"],
        "notes": q_dict["notes"],
        "items": [
            {
                "name": i["name"],
                "qty_milli": i["qty_milli"],
                "unit_price_halalas": i["unit_price_halalas"],
                "net_halalas": i["net_halalas"],
                "vat_halalas": i["vat_halalas"],
                "gross_halalas": i["gross_halalas"],
            }
            for i in item_list
        ],
    }


@public_quotes_router.post("/{token}/respond")
async def public_respond_quote(
    token: str,
    body: PublicRespondIn,
    request: Request,
    _: None = Depends(public()),
) -> dict[str, Any]:
    new_status = "accepted" if body.decision == "accept" else "rejected"
    async with request.app.state.sessionmaker() as db:
        async with db.begin():
            found = (
                await db.execute(
                    text("select tenant_id, quote_id from resolve_quote_by_token(:t)"),
                    {"t": token},
                )
            ).first()
            if found is None:
                raise AppError("NOT_FOUND", status_code=404)
            t_row = (
                await db.execute(
                    text("select status, deleted_at from tenants where id = :tid"),
                    {"tid": found.tenant_id},
                )
            ).first()
            if t_row is None or t_row.status != "active" or t_row.deleted_at is not None:
                raise AppError("NOT_FOUND", status_code=404)

            await db.execute(
                text("select set_config('app.tenant_id', :tid, true)"),
                {"tid": str(found.tenant_id)},
            )
            row = (
                (
                    await db.execute(
                        text(
                            "select status, valid_until from quotes "
                            "where id = :qid and tenant_id = :tid for update"
                        ),
                        {"qid": found.quote_id, "tid": found.tenant_id},
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                raise AppError("NOT_FOUND", status_code=404)
            if row["status"] not in ("draft", "sent"):
                raise AppError("QUOTE_CLOSED", status_code=409)
            if row["valid_until"] < riyadh_today():
                raise AppError("QUOTE_EXPIRED", status_code=422)

            await db.execute(
                text(
                    "update quotes set status = :st, updated_at = now() "
                    "where id = :qid and tenant_id = :tid"
                ),
                {"st": new_status, "qid": found.quote_id, "tid": found.tenant_id},
            )
    return {"status": new_status}
