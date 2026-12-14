"""M12.6 «ملخص الصباح» (owner 2026-12-13, batch 2026-12-16): one short Arabic summary for the shop
each day: yesterday's sales, products near stock-out, batches near expiry, reorder suggestion.
At most ONE model request per shop per day (the first view of the day; kept for the rest of it).
The model only chooses which topics come first, from fixed keys the server checks; every word
and number comes from server templates and report functions (owner rule: the model never writes
text a user sees). If the request fails, is refused, or returns anything else, the same summary
is written without the model, and the day's one request is used up."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from app.ai.provider import ProviderError
from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, key, open_shift, product

MORNING = "/api/v1/reports/morning"
DEFAULT_ORDER = ["sales", "low_stock", "expiry", "reorder"]


class _Spy:
    """Counts the summary requests; answers with `out` (or raises it)."""

    name = "spy"

    def __init__(self, out: Any) -> None:
        self.out = out
        self.calls = 0

    def model_for(self, role: str) -> str:
        return "spy"

    async def complete_json(
        self, role: str, system: str, user: str, context: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        assert role == "summary"
        self.calls += 1
        if isinstance(self.out, Exception):
            raise self.out
        return dict(self.out(context) if callable(self.out) else self.out)


@contextmanager
def _provider(client: AsyncClient, provider: Any) -> Iterator[None]:
    app = client._transport.app  # type: ignore[attr-defined]
    old = app.state.ai_provider
    app.state.ai_provider = provider
    try:
        yield
    finally:
        app.state.ai_provider = old


async def _yesterday_sale(client: AsyncClient, s: Any) -> int:
    latte = product(await catalog(client, s), "لاتيه")
    await open_shift(client, s)
    when = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": latte["id"], "qty_milli": 2000}],
            "payments": [{"method": "cash", "amount": latte["price"] * 2}],
            "occurred_at": when,
        },
        headers=s.auth,
    )
    assert sale.status_code == 201, sale.text
    return int(latte["price"]) * 2


def _money(halalas: int) -> str:
    return f"{halalas // 100}.{halalas % 100:02d} ر.س"


async def test_one_model_request_a_day_and_every_word_from_the_server(
    client: AsyncClient,
) -> None:
    s = await signup_tenant(client, name="مقهى الصباح")
    sold = await _yesterday_sale(client, s)
    spy = _Spy(lambda ctx: {"order": list(reversed(ctx["available"]))})
    with _provider(client, spy):
        first = await client.get(MORNING, headers=s.auth)
        assert first.status_code == 200, first.text
        body = first.json()
        assert body["source"] == "ai"
        assert body["title"] == "ملخص الصباح"
        assert f"مبيعات أمس: {_money(sold)} من 1 عملية." in body["lines"]
        assert body["lines"][-1] == f"مبيعات أمس: {_money(sold)} من 1 عملية."  # model's order
        again = await client.get(MORNING, headers=s.auth)
        assert again.json() == body
    assert spy.calls == 1  # one request for the day, whatever the number of views


async def test_without_the_model_the_same_summary_is_written_and_not_retried(
    client: AsyncClient,
) -> None:
    for out in (ProviderError("busy"), {"order": ["delete_everything", "sales"]}, {"x": 1}):
        s = await signup_tenant(client, name="مقهى بلا نموذج")
        sold = await _yesterday_sale(client, s)
        spy = _Spy(out)
        with _provider(client, spy):
            body = (await client.get(MORNING, headers=s.auth)).json()
            assert body["source"] == "fallback", out
            assert body["lines"][0] == f"مبيعات أمس: {_money(sold)} من 1 عملية."
            assert (await client.get(MORNING, headers=s.auth)).json() == body
        assert spy.calls == 1, out
    s = await signup_tenant(client, name="مقهى بلا مفتاح")
    with _provider(client, None):  # no model configured at all
        body = (await client.get(MORNING, headers=s.auth)).json()
    assert body["source"] == "fallback"
    assert body["lines"][0] == "لم تُسجَّل مبيعات أمس."


async def test_only_who_sees_the_money_and_per_shop(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="مقهى أ للصباح")
    b = await signup_tenant(client, name="مقهى ب للصباح")
    sold = await _yesterday_sale(client, a)
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.get(MORNING, headers=cashier)).status_code == 403
    mine = (await client.get(MORNING, headers=a.auth)).json()
    theirs = (await client.get(MORNING, headers=b.auth)).json()
    assert f"مبيعات أمس: {_money(sold)} من 1 عملية." in mine["lines"]
    assert theirs["lines"][0] == "لم تُسجَّل مبيعات أمس."


def test_money_and_expired_batches_are_said_correctly() -> None:
    """Review 2026-12-16: refunds above sales give a negative amount; batches already past their
    date are named with those that end within 7 days, so the line says both."""
    from app.core.messages import MESSAGES
    from app.reports.morning import _money

    assert _money(-150) == "-1.50 ر.س"
    assert _money(3200) == "32.00 ر.س"
    assert MESSAGES["MORNING_EXPIRY"].startswith("دفعات انتهت أو تنتهي خلال 7 أيام")
