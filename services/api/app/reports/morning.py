"""M12.6 «ملخص الصباح» (owner 2026-12-13): a short Arabic summary for the shop each day.

At most ONE model request per shop per day: the first view of the day asks the model, the
result is kept, and every later view that day reads it. The model never writes what the owner
reads (owner rule): it only gets the topic keys and counts (no names, no amounts) and answers
with the order of the topics; the server checks that order and writes every word from fixed
templates, with numbers from the report functions. If the request fails, is busy, or answers
anything else, the server orders the topics itself («fallback»); the day's request is used up."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from app.core.deps import TenantContext, require
from app.core.errors import AppError
from app.core.messages import MESSAGES
from app.pos import stock
from app.reports.service import RIYADH, low_stock, riyadh_today, sales_summary

router = APIRouter(prefix="/api/v1", tags=["reports"])
log = logging.getLogger("riwaq.ai")

Financial = Annotated[TenantContext, Depends(require("reports.financial"))]
ORDER = ("sales", "low_stock", "expiry", "reorder")  # the server's own order
SYSTEM = (
    "You order the topics of a shop owner's short morning summary by importance. You get the "
    'available topic keys and their counts. Answer JSON only: {"order": [keys]}, using only '
    "the given keys, each once. Do not write any other text."
)


def _money(halalas: int) -> str:
    sign, value = ("-", -halalas) if halalas < 0 else ("", halalas)
    return f"{sign}{value // 100}.{value % 100:02d} ر.س"


def _names(items: list[str]) -> str:
    shown = "، ".join(items[:3])
    rest = len(items) - 3
    return shown if rest <= 0 else MESSAGES["MORNING_MORE"].format(names=shown, n=rest)


async def _facts(ctx: TenantContext) -> tuple[dict[str, str], dict[str, int]]:
    """Each topic's line (server templates) and its count, for the topics that have something."""
    today = riyadh_today()
    start = datetime.combine(today - timedelta(days=1), datetime.min.time(), RIYADH)
    sales = await sales_summary(
        ctx.db, start.astimezone(UTC), (start + timedelta(days=1)).astimezone(UTC)
    )
    lines: dict[str, str] = {}
    counts: dict[str, int] = {"sales": sales["orders_count"]}
    lines["sales"] = (
        MESSAGES["MORNING_SALES"].format(amount=_money(sales["net_sales"]), n=sales["orders_count"])
        if sales["orders_count"]
        else MESSAGES["MORNING_NO_SALES"]
    )
    low = [str(r["name"]) for r in await low_stock(ctx.db)]
    if low:
        lines["low_stock"], counts["low_stock"] = (
            MESSAGES["MORNING_LOW"].format(names=_names(low)),
            len(low),
        )
    soon = [
        str(r.name)
        for r in await ctx.db.execute(
            text(
                "select p.name, min(b.expires_on) as first from stock_batches b "
                "join products p on p.id = b.product_id "
                "left join stock_ledger l on l.batch_id = b.id "
                "where p.deleted_at is null and b.expires_on <= :limit "
                "group by b.id, p.name having coalesce(sum(l.qty_milli), 0) > 0 "
                "order by first, p.name"
            ),
            {"limit": today + timedelta(days=7)},
        )
    ]
    soon = list(dict.fromkeys(soon))
    if soon:
        lines["expiry"], counts["expiry"] = (
            MESSAGES["MORNING_EXPIRY"].format(names=_names(soon)),
            len(soon),
        )
    suggested = [i["name"] for g in (await stock.reorder(ctx))["groups"] for i in g["items"]]
    if suggested:
        lines["reorder"] = MESSAGES["MORNING_REORDER"].format(names=_names(suggested))
        counts["reorder"] = len(suggested)
    return lines, counts


def _checked(raw: Any, available: list[str]) -> list[str] | None:
    """The model's order if it is a list of the available keys, each once; otherwise None."""
    order = raw.get("order") if isinstance(raw, dict) else None
    if not isinstance(order, list) or not order:
        return None
    if any(k not in available for k in order) or len(set(order)) != len(order):
        return None
    return [*order, *(k for k in available if k not in order)]


@router.get("/reports/morning")
async def morning(ctx: Financial, request: Request) -> dict[str, Any]:
    if ctx.principal.branch_ids:  # one summary for the whole shop: not for a branch-only role
        raise AppError("PERMISSION_DENIED", status_code=403)
    day = riyadh_today()
    tenant = ctx.principal.tenant_id
    # Two views at the same moment must not ask the model twice.
    await ctx.db.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"morning:{tenant}"}
    )
    found = (
        await ctx.db.execute(
            text("select lines, source from morning_summaries where day=:d"), {"d": day}
        )
    ).first()
    if found is None:
        lines, counts = await _facts(ctx)
        available = [k for k in ORDER if k in lines]
        provider = request.app.state.ai_provider
        order, source, model, ms = None, "fallback", None, None
        if provider is not None:
            started = time.monotonic()
            try:
                raw = await provider.complete_json(
                    "summary", SYSTEM, json.dumps({"available": available, "counts": counts}),
                    {"available": available, "counts": counts},
                )  # fmt: skip
                order = _checked(raw, available)
            except Exception as exc:  # noqa: BLE001 (any failure: the server writes it alone)
                log.warning("ai.morning failed error=%s", type(exc).__name__)
            ms, model = int((time.monotonic() - started) * 1000), provider.model_for("summary")
        if order is not None:
            source = "ai"
        rows = [lines[k] for k in (order or available)]
        await ctx.db.execute(
            text(
                "insert into morning_summaries (tenant_id, day, lines, source, model, duration_ms) "
                "values (:t, :d, cast(:l as jsonb), :s, :m, :ms)"
            ),
            {"t": tenant, "d": day, "l": json.dumps(rows, ensure_ascii=False), "s": source,
             "m": model, "ms": ms},
        )  # fmt: skip
        stored_lines, stored_source = rows, source
    else:
        stored_lines, stored_source = list(found.lines), str(found.source)
    return {
        "title": MESSAGES["MORNING_TITLE"],
        "day": day.isoformat(),
        "lines": stored_lines,
        "source": stored_source,
    }
