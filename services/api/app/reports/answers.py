"""Assistant report answers from fixed templates; every number is copied from a server
report function (PRD 10.2 step 7). The model only chooses the tool and the period."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.catalog import money
from app.core.messages import AI_REPORT as T
from app.reports.service import (
    compare_periods,
    low_stock,
    period_bounds,
    sales_summary,
    top_products,
)


def qty(milli: int) -> str:
    whole, rest = divmod(milli, 1000)
    return str(whole) if rest == 0 else f"{milli / 1000:g}"


async def answer(
    db: AsyncSession, request: dict[str, Any], branches: Sequence[uuid.UUID] = ()
) -> list[str]:
    tool, period = request["tool"], request.get("period", "today")
    if tool == "low_stock":
        _, _, label = period_bounds("today")
        items = await low_stock(db, branches)
        lines = [T["low_title"]] + [T["low_line"].format(name=i["name"], qty=qty(i["qty_milli"]))
                                    for i in items] if items else [T["low_empty"]]  # fmt: skip
        return [*lines, T["source_stock"].format(label=label)]
    if tool == "compare_periods":
        data = await compare_periods(db, period, request.get("compare_to", "yesterday"), branches)
        a, b, diff = data["first"], data["second"], data["difference"]
        key = "difference_same" if diff == 0 else "difference_up" if diff > 0 else "difference_down"
        return [
            T["net_sales"].format(label=a["label"], amount=money(a["net_sales"])),
            T["net_sales"].format(label=b["label"], amount=money(b["net_sales"])),
            T[key].format(amount=money(abs(diff))),
            T["source_compare"].format(first=a["label"], second=b["label"]),
        ]
    start, end, label = period_bounds(period)
    if tool == "top_products":
        rows = await top_products(db, start, end, branches)
        lines = [T["top_title"].format(label=label)] + [
            T["top_line"].format(rank=n, name=r["name"], qty=qty(r["qty_milli"]),
                                 amount=money(r["gross"]))  # fmt: skip
            for n, r in enumerate(rows, 1)
        ] if rows else [T["top_empty"].format(label=label)]  # fmt: skip
        return [*lines, T["source_sales"].format(label=label)]
    s = await sales_summary(db, start, end, branches)
    lines = [
        T["net_sales"].format(label=label, amount=money(s["net_sales"])),
        T["orders"].format(count=s["orders_count"]),
    ]
    if s["refunds"]:
        lines.append(T["refunds"].format(amount=money(s["refunds"])))
    return [*lines, T["source_sales"].format(label=label)]
