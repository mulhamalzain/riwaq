"""M14.4 (PRD 13.10): deterministic why-changed engine, per-product profitability («تقديري»),
and daily closing summary + audit-logged dispatch."""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import LLMProvider
from app.reports.service import (
    low_stock,
    period_bounds,
    pnl_report,
    riyadh_today,
    sales_breakdown,
)
from app.zatca.service import health as zatca_health

COMPARISONS: dict[str, tuple[str, str]] = {
    "today_vs_yesterday": ("today", "yesterday"),
    "this_week_vs_last_week": ("this_week", "last_week"),
    "this_month_vs_last_month": ("this_month", "last_month"),
}

_ORDER_SYSTEM = (
    "أنت مساعد لترتيب أولوية عوامل تغيّر المبيعات فقط. "
    'أعد JSON بالصيغة {"order": [...]} باستخدام المفاتيح المعطاة فقط.'
)


def _sar_str(halalas: int) -> str:
    return f"{halalas / 100:.2f} ر.س"


def _top_delta_item(
    cur_list: list[dict[str, Any]],
    prev_list: list[dict[str, Any]],
    key_field: str,
    val_field: str,
) -> tuple[str, int] | None:
    cur_map = {str(x[key_field]): int(x[val_field]) for x in cur_list}
    prev_map = {str(x[key_field]): int(x[val_field]) for x in prev_list}
    keys = set(cur_map) | set(prev_map)
    if not keys:
        return None
    best_key = max(keys, key=lambda k: abs(cur_map.get(k, 0) - prev_map.get(k, 0)))
    delta = cur_map.get(best_key, 0) - prev_map.get(best_key, 0)
    if delta == 0:
        return None
    return best_key, delta


def _checked_order(raw: Any, available: list[str]) -> list[str] | None:
    if not isinstance(raw, dict):
        return None
    order = raw.get("order")
    if not isinstance(order, list) or not order:
        return None
    seen: list[str] = []
    for k in order:
        if isinstance(k, str) and k in available and k not in seen:
            seen.append(k)
    if not seen:
        return None
    for k in available:
        if k not in seen:
            seen.append(k)
    return seen


async def why_changed(
    db: AsyncSession,
    comparison: str = "today_vs_yesterday",
    branches: Sequence[uuid.UUID] = (),
    provider: LLMProvider | None = None,
) -> dict[str, Any]:
    cur_key, prev_key = COMPARISONS.get(comparison, ("today", "yesterday"))
    c_start, c_end, c_label = period_bounds(cur_key)
    p_start, p_end, p_label = period_bounds(prev_key)

    hourly = cur_key in ("today", "yesterday")
    cur = await sales_breakdown(db, c_start, c_end, branches, hourly=hourly)
    prev = await sales_breakdown(db, p_start, p_end, branches, hourly=hourly)

    cur_net = int(cur["net_sales_halalas"])
    prev_net = int(prev["net_sales_halalas"])
    delta = cur_net - prev_net
    delta_pct = round((delta * 100.0) / prev_net, 1) if prev_net else None

    factors: dict[str, dict[str, Any]] = {}
    sentences_map: dict[str, str] = {}

    cat_d = _top_delta_item(cur["by_category"], prev["by_category"], "name", "amount_halalas")
    if cat_d:
        name, d_val = cat_d
        direction = "زادت" if d_val > 0 else "انخفضت"
        factors["category"] = {"name": name, "delta_halalas": d_val}
        sentences_map["category"] = (
            f"أعلى فئة تأثيرًا: «{name}» ({direction} بمقدار {_sar_str(abs(d_val))})."
        )

    prod_d = _top_delta_item(cur["top_products"], prev["top_products"], "name", "gross")
    if prod_d:
        name, d_val = prod_d
        direction = "ارتفع" if d_val > 0 else "تراجع"
        factors["product"] = {"name": name, "delta_halalas": d_val}
        sentences_map["product"] = (
            f"أبرز منتج مؤثر: «{name}» ({direction} بمقدار {_sar_str(abs(d_val))})."
        )

    hour_d = _top_delta_item(cur["series"], prev["series"], "bucket", "gross_halalas")
    if hour_d:
        bucket, d_val = hour_d
        factors["hour"] = {"bucket": bucket, "delta_halalas": d_val}
        sentences_map["hour"] = (
            f"الفترة الزمنية الأكثر تغيرًا: {bucket} (فارق {_sar_str(abs(d_val))})."
        )

    br_d = _top_delta_item(cur["by_branch"], prev["by_branch"], "name", "amount_halalas")
    if br_d:
        name, d_val = br_d
        factors["branch"] = {"name": name, "delta_halalas": d_val}
        sentences_map["branch"] = f"الفرع الأعلى أثرًا: «{name}» ({_sar_str(abs(d_val))})."

    available = list(sentences_map.keys())
    order = available
    source = "deterministic"

    if available and provider is not None:
        try:
            payload = {
                "available": available,
                "deltas": {k: int(factors[k]["delta_halalas"]) for k in available},
            }
            raw = await provider.complete_json(
                "summary", _ORDER_SYSTEM, json.dumps(payload), payload
            )
            checked = _checked_order(raw, available)
            if checked:
                order = checked
                source = "ai_ordered"
        except Exception:
            order = available

    if not order:
        sentences = ["لا توجد مبيعات في الفترتين للمقارنة."]
    else:
        sentences = [sentences_map[k] for k in order]

    return {
        "comparison": comparison,
        "current_label": c_label,
        "previous_label": p_label,
        "current_net_halalas": cur_net,
        "previous_net_halalas": prev_net,
        "delta_halalas": delta,
        "delta_pct": delta_pct,
        "factors": factors,
        "sentences": sentences,
        "source": source,
    }


async def product_profitability(
    db: AsyncSession,
    start: datetime,
    end: datetime,
    branches: Sequence[uuid.UUID] = (),
) -> dict[str, Any]:
    rows = (
        await db.execute(
            text(
                """
                select
                  i.product_id,
                  i.name,
                  coalesce(sum(i.qty_milli - i.refunded_qty_milli), 0) as qty_milli,
                  coalesce(sum(i.net), 0) as net_revenue_halalas
                from order_items i
                join orders o on o.id = i.order_id
                where not o.training
                  and o.created_at >= :s
                  and o.created_at < :e
                  and (:all or o.branch_id = any(cast(:branches as uuid[])))
                group by i.product_id, i.name
                having coalesce(sum(i.qty_milli - i.refunded_qty_milli), 0) > 0
                order by net_revenue_halalas desc
                """
            ),
            {"all": not branches, "branches": list(branches), "s": start, "e": end},
        )
    ).all()

    items: list[dict[str, Any]] = []
    for r in rows:
        qty_milli = int(r.qty_milli)
        net_rev = int(r.net_revenue_halalas)
        unit_cost = 0
        estimated = True

        if r.product_id is not None:
            rec_rows = (
                await db.execute(
                    text(
                        """
                        select rl.stock_milli, ing.cost
                        from recipe_lines rl
                        join products ing on ing.id = rl.ingredient_id
                        where rl.product_id = :pid
                        """
                    ),
                    {"pid": r.product_id},
                )
            ).all()
            if rec_rows and all(rr.cost is not None for rr in rec_rows):
                unit_cost = sum(
                    round(int(rr.stock_milli) * int(rr.cost) / 1000.0) for rr in rec_rows
                )
                estimated = False
            else:
                prod_row = (
                    await db.execute(
                        text("select cost from products where id = :pid"),
                        {"pid": r.product_id},
                    )
                ).first()
                if prod_row and prod_row.cost is not None:
                    unit_cost = int(prod_row.cost)
                else:
                    avg_row = (
                        await db.execute(
                            text(
                                "select avg(unit_cost) as avg_c from stock_ledger "
                                "where product_id = :pid and unit_cost is not null"
                            ),
                            {"pid": r.product_id},
                        )
                    ).first()
                    if avg_row and avg_row.avg_c is not None:
                        unit_cost = round(float(avg_row.avg_c))

        total_cost = round((qty_milli / 1000.0) * unit_cost)
        profit = net_rev - total_cost
        margin_pct = round((profit * 100.0) / net_rev, 1) if net_rev else 0.0
        items.append(
            {
                "product_id": str(r.product_id) if r.product_id else None,
                "name": r.name,
                "qty_milli": qty_milli,
                "net_revenue_halalas": net_rev,
                "estimated_unit_cost_halalas": unit_cost,
                "total_cost_halalas": total_cost,
                "profit_halalas": profit,
                "margin_pct": margin_pct,
                "estimated": estimated,
                "cost_note": "تقديري" if estimated else "وصفة",
            }
        )

    return {
        "label": "ربحية المنتجات (تقديري)",
        "items": items,
        "total_revenue_halalas": sum(i["net_revenue_halalas"] for i in items),
        "total_cost_halalas": sum(i["total_cost_halalas"] for i in items),
        "total_profit_halalas": sum(i["profit_halalas"] for i in items),
    }


async def daily_closing_summary(
    db: AsyncSession,
    branches: Sequence[uuid.UUID] = (),
    provider: LLMProvider | None = None,
) -> dict[str, Any]:
    start, end, label = period_bounds("today")
    today = riyadh_today()
    bd = await sales_breakdown(db, start, end, branches, hourly=True)
    pnl = await pnl_report(db, start, end, today, today, branches)
    why = await why_changed(db, "today_vs_yesterday", branches, provider=provider)
    low = await low_stock(db, branches)
    zh = await zatca_health(db)
    pending_zatca = int(zh.get("pending", 0)) + int(zh.get("not_registered", 0))

    return {
        "date": today.isoformat(),
        "label": label,
        "net_sales_halalas": int(bd["net_sales_halalas"]),
        "orders_count": int(bd["orders_count"]),
        "estimated_profit_halalas": int(pnl["estimated_net_profit_halalas"]),
        "estimated_profit_label": "صافي الربح (تقديري)",
        "top_highlight": why["sentences"][0] if why["sentences"] else "",
        "low_stock_count": len(low),
        "pending_zatca_count": pending_zatca,
    }
