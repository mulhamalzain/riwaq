"""M12.a (PRD 13.2 «العروض التلقائية»، 13.6). The owner makes an automatic promotion: a percent
or an amount (per piece) off a product, a category or everything, with an optional first and
last day and optional daily hours («ساعات سعيدة»). The till applies the running promotion to the
line by itself and names it on the sale item; the server checks the promotion really fits that
product at that time, computes the discount from the promotion's own terms (a line discount, so
the invoice, VAT and refunds stay exact) and records the use. An offline sale is judged at the
time it happened, so a promotion stopped later never blocks its sync. Per shop."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, key, open_shift, product

PROMOS = "/api/v1/promotions"
RIYADH = ZoneInfo("Asia/Riyadh")


async def _promo(client: AsyncClient, s: Session, **body: Any) -> dict[str, Any]:
    res = await client.post(PROMOS, json=body, headers=s.auth)
    assert res.status_code == 201, res.text
    return dict(res.json())


async def _sale(
    client: AsyncClient,
    s: Session,
    item: dict[str, Any],
    qty: int,
    pay: int,
    promo: str | None,
    **extra: Any,
) -> Any:
    line: dict[str, Any] = {"product_id": item["id"], "qty_milli": qty * 1000}
    if promo is not None:
        line["promotion_id"] = promo
    body = {
        "idempotency_key": key(),
        "items": [line],
        "payments": [{"method": "cash", "amount": pay}],
        **extra,
    }
    return await client.post("/api/v1/sales", json=body, headers=s.auth)


def _off(price: int, qty: int, percent: int) -> int:
    return (price * qty * percent + 50) // 100


async def test_the_owner_makes_promotions_and_the_cashier_sees_the_running_ones(
    client: AsyncClient, sms: FakeSms
) -> None:
    s = await signup_tenant(client, name="مقهى العروض")
    latte = product(await catalog(client, s), "لاتيه")
    cashier = await _staff_auth(client, sms, s, "cashier")
    body = {"name": "خصم اللاتيه", "kind": "percent", "value": 20, "product_id": latte["id"]}
    assert (await client.post(PROMOS, json=body, headers=cashier)).status_code == 403
    for bad in (
        {**body, "value": 0},
        {**body, "value": 101},
        {**body, "kind": "amount", "value": 50},
        {**body, "name": ""},
        {**body, "category_id": latte["category_id"]},  # a product or a category, not both
        {**body, "starts_on": "2026-12-20", "ends_on": "2026-12-10"},
        {**body, "start_time": "15:00"},  # hours need both ends
        {**body, "start_time": "15:00", "end_time": "15:00"},
    ):
        assert (await client.post(PROMOS, json=bad, headers=s.auth)).status_code == 422, bad
    made = await _promo(client, s, **body, start_time="15:00", end_time="17:00")
    assert (made["name"], made["kind"], made["value"], made["uses"], made["active"]) == (
        "خصم اللاتيه",
        "percent",
        20,
        0,
        True,
    )
    assert (made["target"], made["start_time"], made["end_time"]) == ("لاتيه", "15:00", "17:00")
    stopped = await _promo(client, s, name="خصم قديم", kind="amount", value=300)
    patched = await client.patch(
        f"{PROMOS}/{stopped['id']}", json={"active": False}, headers=s.auth
    )
    assert (patched.status_code, patched.json()["active"]) == (200, False)
    assert [p["name"] for p in (await client.get(PROMOS, headers=s.auth)).json()["items"]] == [
        "خصم قديم",
        "خصم اللاتيه",
    ]
    assert (await client.get(PROMOS, headers=cashier)).status_code == 403
    # The till gets the active ones with their terms and works out the hours itself.
    live = (await client.get(f"{PROMOS}/live", headers=cashier)).json()["items"]
    assert [(p["id"], p["product_id"], p["start_time"]) for p in live] == [
        (made["id"], latte["id"], "15:00")
    ]


async def test_a_promotion_discounts_its_product_line_and_counts_its_use(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى الخصم التلقائي")
    items = await catalog(client, s)
    latte, water = product(items, "لاتيه"), product(items, "ماء")
    price = latte["price"]
    await open_shift(client, s)
    promo = await _promo(client, s, name="خصم اللاتيه", kind="percent", value=20,
                         product_id=latte["id"])  # fmt: skip
    off = _off(price, 2, 20)

    full = await _sale(client, s, latte, 2, price * 2, promo["id"])
    assert (full.status_code, full.json()["code"]) == (422, "PAYMENT_MISMATCH")
    wrong = await _sale(client, s, water, 1, water["price"], promo["id"])
    assert (wrong.status_code, wrong.json()["message"]) == (
        422,
        "هذا العرض لا ينطبق على هذا المنتج الآن. حدّث الشاشة وحاول مرة أخرى.",
    )
    sale = await _sale(client, s, latte, 2, price * 2 - off, promo["id"])
    assert sale.status_code == 201, sale.text
    line = sale.json()["items"][0]
    assert (line["discount"], line["gross"]) == (off, price * 2 - off)
    # Without naming it, a sale is at the full price (the till always names what it applied).
    plain = await _sale(client, s, latte, 1, price, None)
    assert plain.status_code == 201, plain.text
    listed = (await client.get(PROMOS, headers=s.auth)).json()["items"]
    assert listed[0]["uses"] == 1


async def test_an_amount_promotion_on_a_category_is_per_piece_and_never_below_zero(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى المبلغ")
    items = await catalog(client, s)
    latte, water = product(items, "لاتيه"), product(items, "ماء")
    await open_shift(client, s)
    per_piece = await _promo(client, s, name="ثلاثة ريالات", kind="amount", value=300,
                             category_id=latte["category_id"])  # fmt: skip
    sale = await _sale(client, s, latte, 2, latte["price"] * 2 - 600, per_piece["id"])
    assert sale.status_code == 201, sale.text
    assert sale.json()["items"][0]["discount"] == 600
    everything = await _promo(client, s, name="خصم كبير", kind="amount", value=100_000)
    free = await _sale(client, s, water, 1, 0, everything["id"])
    assert free.status_code == 201, free.text
    assert free.json()["items"][0]["gross"] == 0


async def test_a_stopped_promotion_is_refused_now_but_an_offline_sale_in_its_hours_syncs(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى الساعات")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    local = datetime.now(UTC).astimezone(RIYADH)

    def hours(start: int, end: int) -> dict[str, str]:
        return {
            "start_time": (local + timedelta(minutes=start)).strftime("%H:%M"),
            "end_time": (local + timedelta(minutes=end)).strftime("%H:%M"),
        }

    promo = await _promo(client, s, name="ساعة سعيدة", kind="percent", value=50,
                         product_id=latte["id"], **hours(-30, 30))  # fmt: skip
    later = await _promo(client, s, name="ساعة المساء", kind="percent", value=50,
                         product_id=latte["id"], **hours(60, 120))  # fmt: skip
    off = _off(price, 1, 50)
    assert (await _sale(client, s, latte, 1, price - off, later["id"])).status_code == 422
    sold_at = datetime.now(UTC).isoformat()  # while it was still on
    await asyncio.sleep(1.2)
    await client.patch(f"{PROMOS}/{promo['id']}", json={"active": False}, headers=s.auth)
    assert (await _sale(client, s, latte, 1, price - off, promo["id"])).status_code == 422
    # Sold offline inside its hours BEFORE it was stopped, synced after: it syncs. (M12.9: a
    # sale dated after the stop is refused; see the M12.9 test below.)
    queued = await _sale(client, s, latte, 1, price - off, promo["id"], occurred_at=sold_at)
    assert queued.status_code == 201, queued.text
    assert queued.json()["items"][0]["discount"] == off
    # Never outside its hours, nor before it existed.
    outside = await _sale(client, s, latte, 1, price - off, later["id"], occurred_at=sold_at)
    assert outside.status_code == 422
    before = (datetime.now(UTC) - timedelta(minutes=20)).isoformat()  # in its hours, not yet made
    early = await _sale(client, s, latte, 1, price - off, promo["id"], occurred_at=before)
    assert early.status_code == 422


async def test_promotions_are_per_shop(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مقهى أ")
    b = await signup_tenant(client, name="مقهى ب")
    promo = await _promo(client, a, name="خصم أ", kind="percent", value=10)
    latte = product(await catalog(client, b), "لاتيه")
    await open_shift(client, b)
    other = await _sale(client, b, latte, 1, latte["price"] - _off(latte["price"], 1, 10),
                        promo["id"])  # fmt: skip
    assert other.status_code == 422
    patched = await client.patch(f"{PROMOS}/{promo['id']}", json={"active": False}, headers=b.auth)
    assert (patched.status_code, patched.json()["message"]) == (404, "غير موجود.")
    assert (await client.get(PROMOS, headers=b.auth)).json()["items"] == []


async def test_m12_9_an_offline_sale_cannot_use_a_promotion_after_it_was_stopped(
    client: AsyncClient,
) -> None:
    """M12.9 (security, owner 2026-12-15): an offline sale may be dated up to 7 days back, so it
    used to accept a promotion that was already stopped at that time: a cashier could record a
    discount the customer never got. The promotion's stop and restart times are kept; an offline
    sale is judged by whether the promotion was on at the sale's time. Each offline use is listed
    for the owner."""
    s = await signup_tenant(client, name="مقهى الثغرة")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    promo = await _promo(client, s, name="خصم مؤقت", kind="percent", value=50,
                         product_id=latte["id"])  # fmt: skip
    off = _off(price, 1, 50)
    while_on = datetime.now(UTC).isoformat()
    await asyncio.sleep(1.2)
    stop = await client.patch(f"{PROMOS}/{promo['id']}", json={"active": False}, headers=s.auth)
    after_stop = datetime.now(UTC).isoformat()

    # Dated after the stop: refused, whatever the till says.
    cheat = await _sale(client, s, latte, 1, price - off, promo["id"], occurred_at=after_stop)
    assert (cheat.status_code, cheat.json()["code"]) == (422, "PROMOTION_INVALID")
    assert stop.json()["stopped_at"] is not None
    # Sold offline while it was on: still syncs (paid at the counter).
    fair = await _sale(client, s, latte, 1, price - off, promo["id"], occurred_at=while_on)
    assert fair.status_code == 201, fair.text

    # Restarting it does not reopen the time it was stopped.
    await asyncio.sleep(1.2)
    start = await client.patch(f"{PROMOS}/{promo['id']}", json={"active": True}, headers=s.auth)
    assert start.json()["stopped_at"] is None
    again = await _sale(client, s, latte, 1, price - off, promo["id"], occurred_at=after_stop)
    assert again.status_code == 422
    now = await _sale(client, s, latte, 1, price - off, promo["id"],
                      occurred_at=datetime.now(UTC).isoformat())  # fmt: skip
    assert now.status_code == 201, now.text

    # The owner sees every promotion applied to an offline sale.
    report = (await client.get(f"{PROMOS}/offline-uses", headers=s.auth)).json()["items"]
    assert [(r["promotion"], r["discount"]) for r in report] == [("خصم مؤقت", off)] * 2
    assert all(r["sold_at"] and r["synced_at"] and r["cashier"] for r in report)
    online = await _sale(client, s, latte, 1, price - off, promo["id"])
    assert online.status_code == 201, online.text
    report = (await client.get(f"{PROMOS}/offline-uses", headers=s.auth)).json()["items"]
    assert len(report) == 2  # online sales are not listed


async def test_m12_9_a_promotion_stopped_before_its_stops_were_kept_is_stopped_since_made(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    """Review 2026-12-16: a promotion stopped before 0030 has no stop in the book; its stop time
    is unknown, so an offline sale is judged as if it was stopped since it was made."""
    s = await signup_tenant(client, name="مقهى العرض القديم")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    promo = await _promo(client, s, name="خصم قديم", kind="percent", value=50,
                         product_id=latte["id"])  # fmt: skip
    async with owner_engine.begin() as conn:  # stopped the old way: no stop in the book
        await conn.execute(
            text("update promotions set active = false where id = :p"), {"p": promo["id"]}
        )
    sold_at = datetime.now(UTC).isoformat()
    old = await _sale(client, s, latte, 1, price - _off(price, 1, 50), promo["id"],
                      occurred_at=sold_at)  # fmt: skip
    assert (old.status_code, old.json()["code"]) == (422, "PROMOTION_INVALID")


async def test_m12_12_an_offline_sale_with_an_hours_promotion_needs_a_manager(
    client: AsyncClient, sms: FakeSms
) -> None:
    """M12.12 (owner decision 2026-12-16, «يحتاج مديرًا»): an online till could date a sale
    back into a past happy hour, and the server cannot tell it from a real offline sale. So an
    offline sale that uses a promotion with daily hours is accepted only from a user with
    «عروض الساعات في البيع بلا اتصال» (owner and manager; not the cashier). Online sales and
    promotions without hours are not affected."""
    s = await signup_tenant(client, name="مقهى المدير")
    latte = product(await catalog(client, s), "لاتيه")
    price = latte["price"]
    await open_shift(client, s)
    local = datetime.now(UTC).astimezone(RIYADH)
    happy = await _promo(client, s, name="ساعة سعيدة", kind="percent", value=50,
                         product_id=latte["id"],
                         start_time=(local - timedelta(minutes=30)).strftime("%H:%M"),
                         end_time=(local + timedelta(minutes=30)).strftime("%H:%M"))  # fmt: skip
    plain = await _promo(client, s, name="خصم دائم", kind="percent", value=10,
                         product_id=latte["id"])  # fmt: skip
    cashier: Any = SimpleNamespace(auth=await _staff_auth(client, sms, s, "cashier"))
    half, tenth = _off(price, 1, 50), _off(price, 1, 10)
    now = datetime.now(UTC).isoformat()

    refused = await _sale(client, cashier, latte, 1, price - half, happy["id"], occurred_at=now)
    assert (refused.status_code, refused.json()["message"]) == (
        422,
        "عروض الساعات في البيع بلا اتصال تحتاج مديرًا.",
    )
    no_hours = await _sale(client, cashier, latte, 1, price - tenth, plain["id"], occurred_at=now)
    assert no_hours.status_code == 201, no_hours.text
    online = await _sale(client, cashier, latte, 1, price - half, happy["id"])
    assert online.status_code == 201, online.text
    manager = await _sale(client, s, latte, 1, price - half, happy["id"], occurred_at=now)
    assert manager.status_code == 201, manager.text
