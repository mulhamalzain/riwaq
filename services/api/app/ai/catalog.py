"""Catalog operations from the assistant (PRD 10.1 «إدارة الكتالوج بتأكيد»): create_product
and update_price. Names are resolved against the tenant's own catalog (RLS applies); the
preview text comes from fixed templates; apply and undo are audited like manual edits."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.ops import CreateProduct, CreatePromotion, UpdateLoyaltyRule, UpdatePrice, parse_ops
from app.ai.provider import normalize
from app.config_engine.templates import is_service
from app.core import audit
from app.core.deps import TenantContext
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.messages import AI_PREVIEW, AI_REFUSALS, AI_STATUS, MESSAGES
from app.pos import promotions
from app.pos.loyalty import get_program
from app.pos.rewards import create_card


class CatalogRefusalError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def money(halalas: int) -> str:
    """Western digits, symbol after the amount (PRD 0)."""
    return f"{halalas // 100}.{halalas % 100:02d} ر.س"


def name_key(name: str) -> str:
    """Comparison key for product/category names (owner rule 2026-11-20): diacritics and
    tatweel removed, أ/إ/آ -> ا, ة -> ه, ى -> ي, and a leading «ال» dropped.
    Matching: an exact key match wins (so «اللاتيه» -> «لاتيه», not «آيس لاتيه»); only when
    there is no exact match is a single containing name accepted; a name that is truly
    duplicated (two products with the same key) is refused, never guessed."""
    t = normalize(name)
    return t[2:] if t.startswith("ال") and len(t) > 4 else t


async def _find(db: AsyncSession, table: str, name: str) -> Any:
    """Exact (normalised) match first, then a single containing match; never a guess."""
    rows = (
        await db.execute(
            text(f"select * from {table} where deleted_at is null")  # noqa: S608 (fixed names)
        )
    ).all()
    want = name_key(name)
    exact = [r for r in rows if name_key(r.name) == want]
    if len(exact) == 1:
        return exact[0]
    near = [r for r in rows if want and (want in name_key(r.name) or name_key(r.name) in want)]
    return near[0] if len(near) == 1 else None


async def _sells_services(db: AsyncSession) -> bool:
    kind = (
        await db.execute(
            text(
                "select business_type from tenants "
                "where id = nullif(current_setting('app.tenant_id', true), '')::uuid"
            )
        )
    ).scalar_one()
    return is_service(kind)


async def resolve(
    db: AsyncSession, raw_ops: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Turn create_product/update_price into a concrete plan + preview lines."""
    plan: list[dict[str, Any]] = []
    lines: list[str] = []
    noun = "خدمة" if await _sells_services(db) else "منتج"
    for op in parse_ops(raw_ops):
        if isinstance(op, CreateProduct):
            category = await _find(db, "categories", op.category) if op.category else None
            plan.append({
                "op": "create_product", "name": op.name, "price": op.price,
                "category_id": str(category.id) if category else None,
                "category_name": category.name if category else op.category,
            })  # fmt: skip
            if op.category:
                cat = category.name if category else op.category
                lines.append(AI_PREVIEW["create_product"].format(
                    noun=noun, name=op.name, price=money(op.price), category=cat))  # fmt: skip
            else:
                lines.append(AI_PREVIEW["create_product_plain"].format(
                    noun=noun, name=op.name, price=money(op.price)))  # fmt: skip
        elif isinstance(op, UpdatePrice):
            product = await _find(db, "products", op.product)
            if product is None:
                raise CatalogRefusalError(AI_REFUSALS["product_not_found"])
            new = op.price if op.price is not None else product.price + (op.price_delta or 0)
            if new < 0:
                raise CatalogRefusalError(AI_REFUSALS["negative_price"])
            plan.append({"op": "update_price", "id": str(product.id), "old": product.price,
                         "new": new})  # fmt: skip
            lines.append(AI_PREVIEW["update_price"].format(
                name=product.name, old=money(product.price), new=money(new)))  # fmt: skip
        elif isinstance(op, UpdateLoyaltyRule):
            await _loyalty_step(db, op, plan, lines)
        elif isinstance(op, CreatePromotion):
            await _promotion_step(db, op, plan, lines)
    return plan, lines


async def _loyalty_step(
    db: AsyncSession, op: UpdateLoyaltyRule, plan: list[dict[str, Any]], lines: list[str]
) -> None:
    """M12.b: a stamp card on a product or category, or the points rate (0 = points off)."""
    if op.stamps_required is not None:
        if op.reward == "discount":
            raise CatalogRefusalError(AI_REFUSALS["stamps_free_only"])
        product = await _find(db, "products", op.product) if op.product else None
        category = (
            await _find(db, "categories", op.product) if op.product and product is None else None
        )
        target = product or category
        if target is None:
            raise CatalogRefusalError(AI_REFUSALS["loyalty_target"])
        plan.append({
            "op": "add_stamp_card", "needed": op.stamps_required, "target": target.name,
            "product_id": str(product.id) if product else None,
            "category_id": str(category.id) if category else None,
        })  # fmt: skip
        name = MESSAGES["CARD_NAME"].format(n=op.stamps_required, target=target.name)
        lines.append(AI_PREVIEW["add_stamp_card"].format(name=name))
    elif op.points_per_riyal is not None:
        old = (await get_program(db)).payload()
        rate = op.points_per_riyal
        new = {**old, "enabled": rate > 0, "points_per_riyal": rate or old["points_per_riyal"]}
        plan.append({"op": "set_points", "old": old, "new": new})
        lines.append(AI_PREVIEW["points_on"].format(n=rate) if rate else AI_PREVIEW["points_off"])
    else:
        raise CatalogRefusalError(AI_STATUS["unclear"])


async def _promotion_step(
    db: AsyncSession, op: CreatePromotion, plan: list[dict[str, Any]], lines: list[str]
) -> None:
    """M12.a: an automatic promotion on a product, a category (by name) or everything."""
    product = category = None
    today = datetime.now(UTC).astimezone(promotions.RIYADH).date()
    wanted = op.product or op.category
    if wanted:
        product = await _find(db, "products", wanted)
        category = None if product else await _find(db, "categories", wanted)
        if product is None and category is None:
            raise CatalogRefusalError(AI_REFUSALS["promo_target"])
    try:
        body = promotions.PromotionIn.model_validate({
            "name": op.label,
            "kind": "percent" if op.percent is not None else "amount",
            "value": op.percent if op.percent is not None else op.amount or 0,
            "product_id": product.id if product else None,
            "category_id": category.id if category else None,
            "start_time": op.starts,
            "end_time": op.ends,
            "starts_on": today if op.days else None,
            "ends_on": today + timedelta(days=op.days - 1) if op.days else None,
        })  # fmt: skip
    except ValidationError as exc:  # both or neither amount, bad hours, under one riyal
        raise CatalogRefusalError(AI_STATUS["unclear"]) from exc
    if op.percent is not None and op.amount is not None:
        raise CatalogRefusalError(AI_STATUS["unclear"])
    plan.append({"op": "add_promotion", "body": body.model_dump(mode="json")})
    off = (
        AI_PREVIEW["promo_percent"].format(n=body.value)
        if body.kind == "percent"
        else AI_PREVIEW["promo_amount"].format(amount=money(body.value))
    )
    target = product or category
    hours = AI_PREVIEW["promo_hours"].format(start=op.starts, end=op.ends) if op.starts else ""
    if body.ends_on is None:
        days = ""
    elif body.ends_on == today:
        days = AI_PREVIEW["promo_today"]
    else:
        days = AI_PREVIEW["promo_until"].format(date=body.ends_on.strftime("%d/%m/%Y"))
    lines.append(AI_PREVIEW["add_promotion"].format(
        name=body.name, off=off, hours=hours + days,
        target=AI_PREVIEW["promo_target"].format(name=target.name) if target
        else AI_PREVIEW["promo_all"],
    ))  # fmt: skip


async def _save_program(ctx: TenantContext, program: dict[str, Any]) -> None:
    await ctx.db.execute(
        text(
            "insert into loyalty_programs (tenant_id, enabled, points_per_riyal, point_value, "
            "expiry_days, updated_by) values (:t, :e, :ppr, :pv, :x, :u) "
            "on conflict (tenant_id) do update set enabled=excluded.enabled, "
            "points_per_riyal=excluded.points_per_riyal, point_value=excluded.point_value, "
            "expiry_days=excluded.expiry_days, updated_by=excluded.updated_by, updated_at=now()"
        ),
        {
            "t": ctx.principal.tenant_id,
            "e": program["enabled"],
            "ppr": program["points_per_riyal"],
            "pv": program["point_value"],
            "x": program["expiry_days"],
            "u": ctx.principal.user_id,
        },
    )


# Steps the owner does in the settings screens by hand (need settings.edit to apply).
SETTINGS_STEPS = {"add_stamp_card", "set_points", "add_promotion"}


async def apply_plan(ctx: TenantContext, plan: list[dict[str, Any]]) -> dict[str, Any]:
    """Execute the plan; returns what undo needs. Raises CatalogRefusalError if a price
    changed since the preview."""
    undo: dict[str, Any] = {
        "created": [], "categories": [], "prices": [], "cards": [], "points": [],
        "promotions": [],
    }  # fmt: skip
    tenant, actor = ctx.principal.tenant_id, ctx.principal.user_id
    service = await _sells_services(ctx.db)
    for step in plan:
        if step["op"] == "create_product":
            category_id = step["category_id"]
            if category_id is None and step["category_name"]:
                category_id = str(uuid7())
                await ctx.db.execute(
                    text("insert into categories (id, tenant_id, name) values (:id, :t, :n)"),
                    {"id": category_id, "t": tenant, "n": step["category_name"]},
                )
                undo["categories"].append(category_id)
            pid = uuid7()
            await ctx.db.execute(
                text(
                    "insert into products (id, tenant_id, category_id, name, price, kind, "
                    "track_stock, created_by) "
                    "values (:id, :t, cast(:c as uuid), :n, :p, :k, :ts, :u)"
                ),  # fmt: skip
                {
                    "id": pid,
                    "t": tenant,
                    "c": category_id,
                    "n": step["name"],
                    "p": step["price"],
                    "k": "service" if service else "item",
                    "ts": not service,
                    "u": actor,
                },  # fmt: skip
            )
            after = {"name": step["name"], "price": step["price"], "via": "ai"}
            await audit.record(ctx.db, tenant_id=tenant, actor=actor, action="product.created",
                               entity="product", entity_id=pid, after=after)  # fmt: skip
            undo["created"].append(str(pid))
        elif step["op"] == "add_stamp_card":
            card_id = await create_card(
                ctx,
                uuid.UUID(step["product_id"]) if step["product_id"] else None,
                uuid.UUID(step["category_id"]) if step["category_id"] else None,
                step["target"],
                step["needed"],
            )
            await audit.record(ctx.db, tenant_id=tenant, actor=actor, action="loyalty.card.add",
                               entity="stamp_card", entity_id=card_id,
                               after={"needed": step["needed"], "via": "ai"})  # fmt: skip
            undo["cards"].append(str(card_id))
        elif step["op"] == "add_promotion":
            try:
                made = await promotions.create(
                    ctx, promotions.PromotionIn.model_validate(step["body"])
                )
            except AppError as exc:  # the product or category was removed meanwhile
                raise CatalogRefusalError("stale") from exc
            undo["promotions"].append(str(made.id))
        elif step["op"] == "set_points":
            if (await get_program(ctx.db)).payload() != step["old"]:
                raise CatalogRefusalError("stale")
            await _save_program(ctx, step["new"])
            await audit.record(ctx.db, tenant_id=tenant, actor=actor, action="loyalty.program",
                               entity="loyalty", before=step["old"],
                               after={**step["new"], "via": "ai"})  # fmt: skip
            undo["points"].append(step)
        else:
            res = await ctx.db.execute(
                text(
                    "update products set price=:new, updated_at=now() "
                    "where id=:id and price=:old and deleted_at is null"
                ),  # fmt: skip
                {"new": step["new"], "old": step["old"], "id": uuid.UUID(step["id"])},
            )
            if res.rowcount != 1:  # type: ignore[attr-defined]
                raise CatalogRefusalError("stale")
            await audit.record(ctx.db, tenant_id=tenant, actor=actor, action="product.updated",
                               entity="product", entity_id=uuid.UUID(step["id"]),
                               before={"price": step["old"]},
                               after={"price": step["new"], "via": "ai"})  # fmt: skip
            undo["prices"].append(step)
    return undo


async def undo_plan(ctx: TenantContext, undo: dict[str, Any]) -> None:
    """Reverse an applied plan, or raise CatalogRefusalError and undo nothing:
    «sold» if a created product was already sold, «stale» if a price changed meanwhile."""
    for pid in undo["created"]:
        used = (
            await ctx.db.execute(
                text("select 1 from order_items where product_id=:id limit 1"),
                {"id": uuid.UUID(pid)},
            )
        ).first()
        if used:
            raise CatalogRefusalError("sold")
    for step in undo["prices"]:
        current = (
            await ctx.db.execute(
                text("select price from products where id=:id"), {"id": uuid.UUID(step["id"])}
            )
        ).first()
        if current is None or current.price != step["new"]:
            raise CatalogRefusalError("stale")
    for cid in undo.get("cards", []):
        stamped = (
            await ctx.db.execute(
                text("select 1 from stamp_ledger where card_id=:id limit 1"), {"id": uuid.UUID(cid)}
            )
        ).first()
        if stamped:
            raise CatalogRefusalError("stale")
    for step in undo.get("points", []):
        if (await get_program(ctx.db)).payload() != step["new"]:
            raise CatalogRefusalError("stale")
    for pid in undo.get("promotions", []):
        used = (
            await ctx.db.execute(
                text("select 1 from promotion_uses where promotion_id=:id limit 1"),
                {"id": uuid.UUID(pid)},
            )
        ).first()
        if used:
            raise CatalogRefusalError("promo_used")
    for pid in undo.get("promotions", []):
        await ctx.db.execute(text("delete from promotions where id=:id"), {"id": uuid.UUID(pid)})
    for cid in undo.get("cards", []):
        await ctx.db.execute(
            text("update stamp_cards set active=false where id=:id"), {"id": uuid.UUID(cid)}
        )
    for step in undo.get("points", []):
        await _save_program(ctx, step["old"])
    for step in undo["prices"]:
        await ctx.db.execute(
            text("update products set price=:old, updated_at=now() where id=:id"),
            {"old": step["old"], "id": uuid.UUID(step["id"])},
        )
    for pid in undo["created"]:
        await ctx.db.execute(
            text("update products set deleted_at=now() where id=:id"), {"id": uuid.UUID(pid)}
        )
    for cid in undo["categories"]:
        await ctx.db.execute(
            text("update categories set deleted_at=now() where id=:id"), {"id": uuid.UUID(cid)}
        )
    await audit.record(ctx.db, tenant_id=ctx.principal.tenant_id, actor=ctx.principal.user_id,
                       action="ai.undone", entity="catalog", after=undo)  # fmt: skip
