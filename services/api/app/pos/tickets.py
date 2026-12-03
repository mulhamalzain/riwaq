"""Tables and open tickets (M10.1, PRD 13.8, 18.2 path 6). A dine-in order sits on a table while
items are added in rounds; the kitchen reads the items (M10.2); paying turns it into a sale (M10.4).
Prices and totals always come from the catalog and the server, never from the screen."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.ids import uuid7
from app.pos.money import Line, compute_line
from app.pos.router import open_session, prices_inclusive, resolve_branch

router = APIRouter(prefix="/api/v1", tags=["tables"])

Seller = Annotated[TenantContext, Depends(require("pos.sell"))]
CatalogEditor = Annotated[TenantContext, Depends(require("catalog.edit"))]

DEFAULT_SECTION = "الصالة"


class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    seats: int = Field(default=4, ge=1, le=50)
    section: str | None = Field(default=None, min_length=1, max_length=60)


PLAN_COLUMNS = frozenset({"name", "seats", "shape", "x", "y"})


class TablePatch(BaseModel):
    """M10.7: what the owner edits on the plan (place, shape, seats, name)."""

    name: str | None = Field(default=None, min_length=1, max_length=60)
    seats: int | None = Field(default=None, ge=1, le=50)
    shape: Literal["square", "round", "rect"] | None = None
    x: int | None = Field(default=None, ge=0, le=11)
    y: int | None = Field(default=None, ge=0, le=7)


class TicketItemIn(BaseModel):
    product_id: uuid.UUID
    qty_milli: int = Field(gt=0, le=1_000_000)
    note: str | None = Field(default=None, max_length=200)


class TicketIn(BaseModel):
    table_id: uuid.UUID | None = None
    items: list[TicketItemIn] = Field(min_length=1, max_length=100)


class RoundIn(BaseModel):
    items: list[TicketItemIn] = Field(min_length=1, max_length=100)


# ------------------------------------------------------------------------ helpers


async def _section_id(db: AsyncSession, tenant_id: uuid.UUID, name: str) -> uuid.UUID:
    row = (
        await db.execute(text("select id from table_sections where name=:n"), {"n": name})
    ).first()
    if row is not None:
        return uuid.UUID(str(row.id))
    sid = uuid7()
    await db.execute(
        text(
            "insert into table_sections (id, tenant_id, name, sort) "
            "values (:id, :t, :n, (select coalesce(max(sort), -1) + 1 from table_sections))"
        ),
        {"id": sid, "t": tenant_id, "n": name},
    )
    return sid


async def add_table(
    db: AsyncSession, tenant_id: uuid.UUID, name: str, seats: int, section: str
) -> uuid.UUID:
    tid = uuid7()
    section_id = await _section_id(db, tenant_id, section)
    # M10.7: the next free place on the section's grid, row by row.
    taken = {
        (r.x, r.y)
        for r in await db.execute(
            text("select x, y from dining_tables where section_id=:s and deleted_at is null"),
            {"s": section_id},
        )
    }
    x, y = next(((c, r) for r in range(8) for c in range(12) if (c, r) not in taken), (0, 0))
    await db.execute(
        text(
            "insert into dining_tables (id, tenant_id, section_id, name, seats, sort, x, y) values "
            "(:id, :t, :s, :n, :seats, (select coalesce(max(sort), -1) + 1 from dining_tables), "
            ":x, :y)"
        ),
        {"id": tid, "t": tenant_id, "s": section_id, "n": name, "seats": seats, "x": x, "y": y},
    )
    return tid


async def seed_tables(db: AsyncSession, tenant_id: uuid.UUID, count: int) -> None:
    """A dine-in template starts with «طاولة 1..n» in «الصالة»; the owner renames or adds."""
    for n in range(1, count + 1):
        await add_table(db, tenant_id, f"طاولة {n}", 4, DEFAULT_SECTION)


TableStatus = Literal["free", "busy", "bill"]


async def _ticket(db: AsyncSession, ticket_id: uuid.UUID, lock: bool = False) -> Any:
    query = (
        "select t.*, d.name as table_name from tickets t "
        "left join dining_tables d on d.id = t.table_id where t.id=:id"
    )
    row = (
        await db.execute(text(query + (" for update of t" if lock else "")), {"id": ticket_id})
    ).first()
    if row is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    return row


async def ticket_payload(db: AsyncSession, ticket_id: uuid.UUID) -> dict[str, Any]:
    t = await _ticket(db, ticket_id)
    inclusive = await prices_inclusive(db)
    rows = await db.execute(
        text(
            "select id, product_id, name, unit_price, qty_milli, tax_bp, note, round, "
            "kitchen_status, paid_order_id from ticket_items where ticket_id=:t "
            "order by round, id"
        ),
        {"t": ticket_id},
    )
    items: list[dict[str, Any]] = []
    total = 0
    due = 0  # M10.4: what is still to pay
    for r in rows:
        gross = compute_line(Line(r.unit_price, r.qty_milli, r.tax_bp), inclusive=inclusive).gross
        total += gross
        due += 0 if r.paid_order_id else gross
        items.append(
            {
                "id": str(r.id),
                "product_id": str(r.product_id),
                "name": r.name,
                "unit_price": r.unit_price,
                "qty_milli": r.qty_milli,
                "note": r.note,
                "round": r.round,
                "kitchen_status": r.kitchen_status,
                "gross": gross,
                "paid": r.paid_order_id is not None,
            }
        )
    return {
        "id": str(t.id),
        "number": t.number,
        "status": t.status,
        "table_id": str(t.table_id) if t.table_id else None,
        "table_name": t.table_name,
        "bill_requested": t.bill_requested_at is not None,
        "created_at": t.created_at.isoformat(),
        "items": items,
        "total": total,
        "due": due,
    }


async def _add_items(
    ctx: TenantContext, ticket_id: uuid.UUID, items: list[TicketItemIn], round_no: int
) -> None:
    ids = list({i.product_id for i in items})
    products = {
        r.id: r
        for r in await ctx.db.execute(
            text("select * from products where id = any(:ids) and deleted_at is null"),
            {"ids": ids},
        )
    }
    for item in items:
        p = products.get(item.product_id)
        if p is None or not p.available:
            raise AppError("PRODUCT_UNAVAILABLE", status_code=422)
        if p.kind != "weighed" and item.qty_milli % 1000:
            raise AppError("WHOLE_PIECES", status_code=422)
        await ctx.db.execute(
            text(
                "insert into ticket_items (id, tenant_id, ticket_id, product_id, name, unit_price, "
                "qty_milli, tax_bp, note, round) values (:id, :t, :tk, :p, :n, :up, :q, :tax, "
                ":note, :r)"
            ),
            {
                "id": uuid7(),
                "t": ctx.principal.tenant_id,
                "tk": ticket_id,
                "p": p.id,
                "n": p.name,
                "up": p.price,
                "q": item.qty_milli,
                "tax": p.tax_bp,
                "note": item.note,
                "r": round_no,
            },
        )


def _notify(tasks: BackgroundTasks, request: Request, ctx: TenantContext) -> None:
    from app.pos.kitchen import notify_kitchen  # the kitchen module imports this one

    notify_kitchen(tasks, request, ctx.principal.tenant_id)


# ------------------------------------------------------------------------- tables


@router.get("/tables")
async def list_tables(ctx: Seller) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text(
            "select d.id, d.name, d.seats, d.shape, d.x, d.y, s.name as section, "
            "t.id as ticket_id, t.bill_requested_at, "
            "floor(extract(epoch from now() - t.created_at) / 60) as seated "
            "from dining_tables d "
            "left join table_sections s on s.id = d.section_id "
            "left join tickets t on t.table_id = d.id and t.status = 'open' "
            "where d.deleted_at is null order by s.sort nulls first, d.sort, d.id"
        )
    )
    items = []
    for r in rows:
        status: TableStatus = (
            "free" if r.ticket_id is None else ("bill" if r.bill_requested_at else "busy")
        )
        items.append(
            {
                "id": str(r.id),
                "name": r.name,
                "seats": r.seats,
                "section": r.section,
                "status": status,
                "ticket_id": str(r.ticket_id) if r.ticket_id else None,
                "shape": r.shape,
                "x": r.x,
                "y": r.y,
                "seated_minutes": int(r.seated) if r.ticket_id else None,
            }
        )
    return {"items": items}


@router.post("/tables", status_code=201)
async def create_table(body: TableIn, ctx: CatalogEditor) -> dict[str, Any]:
    tid = await add_table(
        ctx.db, ctx.principal.tenant_id, body.name, body.seats, body.section or DEFAULT_SECTION
    )
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="table.created",
        entity="table",
        entity_id=tid,
        after=body.model_dump(),
    )
    return {"id": str(tid)}


@router.patch("/tables/{table_id}")
async def update_table(table_id: uuid.UUID, body: TablePatch, ctx: CatalogEditor) -> dict[str, Any]:
    """M10.7: move a table on the plan, or change its shape, seats or name."""
    found = (
        await ctx.db.execute(
            text("select id from dining_tables where id=:id and deleted_at is null for update"),
            {"id": table_id},
        )
    ).first()
    if found is None:  # missing or another shop's (RLS)
        raise AppError("NOT_FOUND", status_code=404)
    changes = body.model_dump(exclude_none=True)
    try:
        async with ctx.db.begin_nested():
            # One statement for all changes: moving to (4, 2) must not pass through (4, 0).
            # Column names come from TablePatch's fixed fields only, never from the request.
            sets = ", ".join(f"{column}=:{column}" for column in changes if column in PLAN_COLUMNS)
            if sets:
                await ctx.db.execute(
                    text(f"update dining_tables set {sets} where id=:id"),  # noqa: S608
                    {**changes, "id": table_id},
                )
    except IntegrityError as exc:
        if "dining_tables_one_per_place" not in str(exc.orig):
            raise
        raise AppError("TABLE_SPOT_TAKEN", status_code=409) from exc
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="table.updated",
        entity="table",
        entity_id=table_id,
        after=changes,
    )
    return {"id": str(table_id)}


# ------------------------------------------------------------------------ tickets


@router.get("/tickets")
async def list_tickets(ctx: Seller) -> dict[str, Any]:
    rows = await ctx.db.execute(
        text("select id from tickets where status='open' order by created_at, id")
    )
    return {"items": [await ticket_payload(ctx.db, r.id) for r in rows]}


@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: uuid.UUID, ctx: Seller) -> dict[str, Any]:
    return await ticket_payload(ctx.db, ticket_id)


@router.post("/tickets", status_code=201)
async def open_ticket(
    body: TicketIn, ctx: Seller, request: Request, tasks: BackgroundTasks
) -> dict[str, Any]:
    branch = await resolve_branch(ctx, None)
    if await open_session(ctx.db, branch) is None:
        raise AppError("SHIFT_REQUIRED", status_code=409)
    if body.table_id is not None:
        found = (
            await ctx.db.execute(
                text("select 1 from dining_tables where id=:id and deleted_at is null"),
                {"id": body.table_id},
            )
        ).first()
        if found is None:
            raise AppError("NOT_FOUND", status_code=404)
    # One number sequence per branch and Riyadh day; the lock keeps two cashiers apart.
    await ctx.db.execute(text("select pg_advisory_xact_lock(hashtext(:b))"), {"b": str(branch)})
    number = (
        await ctx.db.execute(
            text(
                "select coalesce(max(number), 0) + 1 from tickets where branch_id=:b and "
                "(created_at at time zone 'Asia/Riyadh')::date = "
                "(now() at time zone 'Asia/Riyadh')::date"
            ),
            {"b": branch},
        )
    ).scalar_one()
    ticket_id = uuid7()
    try:
        async with ctx.db.begin_nested():
            await ctx.db.execute(
                text(
                    "insert into tickets (id, tenant_id, branch_id, table_id, number, created_by) "
                    "values (:id, :t, :b, :tbl, :n, :u)"
                ),
                {
                    "id": ticket_id,
                    "t": ctx.principal.tenant_id,
                    "b": branch,
                    "tbl": body.table_id,
                    "n": number,
                    "u": ctx.principal.user_id,
                },
            )
    except IntegrityError as exc:
        if "tickets_one_open_per_table" not in str(exc.orig):
            raise
        raise AppError("TABLE_BUSY", status_code=409) from exc
    await _add_items(ctx, ticket_id, body.items, 1)
    await audit.record(
        ctx.db,
        tenant_id=ctx.principal.tenant_id,
        actor=ctx.principal.user_id,
        action="ticket.opened",
        entity="ticket",
        entity_id=ticket_id,
        after=body.model_dump(mode="json"),
    )
    _notify(tasks, request, ctx)
    return await ticket_payload(ctx.db, ticket_id)


@router.post("/tickets/{ticket_id}/items")
async def add_round(
    ticket_id: uuid.UUID, body: RoundIn, ctx: Seller, request: Request, tasks: BackgroundTasks
) -> dict[str, Any]:
    t = await _ticket(ctx.db, ticket_id, lock=True)
    if t.status != "open":
        raise AppError("TICKET_CLOSED", status_code=409)
    last = (
        await ctx.db.execute(
            text("select coalesce(max(round), 0) from ticket_items where ticket_id=:t"),
            {"t": ticket_id},
        )
    ).scalar_one()
    await _add_items(ctx, ticket_id, body.items, int(last) + 1)
    await ctx.db.execute(
        text("update tickets set updated_at=now(), bill_requested_at=null where id=:id"),
        {"id": ticket_id},
    )
    _notify(tasks, request, ctx)
    return await ticket_payload(ctx.db, ticket_id)


@router.post("/tickets/{ticket_id}/bill")
async def request_bill(ticket_id: uuid.UUID, ctx: Seller) -> dict[str, Any]:
    t = await _ticket(ctx.db, ticket_id, lock=True)
    if t.status != "open":
        raise AppError("TICKET_CLOSED", status_code=409)
    await ctx.db.execute(
        text("update tickets set bill_requested_at=now(), updated_at=now() where id=:id"),
        {"id": ticket_id},
    )
    return await ticket_payload(ctx.db, ticket_id)
