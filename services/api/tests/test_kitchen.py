"""M10.2 (PRD 13.8, 18.2 path 6): the kitchen screen lists what was sent from the tables, marks
«بدأ التحضير» then «جاهز», and hears about new orders right away (a stream it can listen to).
The «المطبخ» role sees the kitchen only; other shops see nothing."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from tests.api_helpers import FakeSms, Session, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, key, open_shift, product

KITCHEN = "/api/v1/kitchen"


async def _order(client: AsyncClient, s: Session) -> dict[str, Any]:
    cat = await catalog(client, s)
    table = (await client.get("/api/v1/tables", headers=s.auth)).json()["items"][0]
    res = await client.post(
        "/api/v1/tickets",
        json={
            "table_id": table["id"],
            "items": [
                {"product_id": product(cat, "كباب لحم")["id"], "qty_milli": 2000, "note": "حار"}
            ],
        },
        headers=s.auth,
    )
    assert res.status_code == 201, res.text
    return dict(res.json())


async def test_kitchen_lists_orders_and_moves_them_to_ready(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم المطبخ", business_type="restaurant")
    await open_shift(client, s)
    ticket = await _order(client, s)

    board = (await client.get(KITCHEN, headers=s.auth)).json()["items"]
    assert [(t["number"], t["table_name"]) for t in board] == [(1, "طاولة 1")]
    assert [
        (i["name"], i["qty_milli"], i["note"], i["kitchen_status"]) for i in board[0]["items"]
    ] == [("كباب لحم", 2000, "حار", "new")]

    start = await client.post(f"{KITCHEN}/tickets/{ticket['id']}/start", headers=s.auth)
    assert start.status_code == 200, start.text
    assert {i["kitchen_status"] for i in start.json()["items"]} == {"preparing"}
    ready = await client.post(f"{KITCHEN}/tickets/{ticket['id']}/ready", headers=s.auth)
    assert {i["kitchen_status"] for i in ready.json()["items"]} == {"ready"}
    # Ready orders leave the kitchen list once served; until then they stay, marked ready.
    served = await client.post(f"{KITCHEN}/tickets/{ticket['id']}/served", headers=s.auth)
    assert served.status_code == 200, served.text
    assert (await client.get(KITCHEN, headers=s.auth)).json()["items"] == []


async def test_kitchen_role_sees_the_kitchen_only(client: AsyncClient, sms: FakeSms) -> None:
    owner = await signup_tenant(client, name="مطعم الأدوار", business_type="restaurant")
    await open_shift(client, owner)
    await _order(client, owner)
    cook = await _staff_auth(client, sms, owner, "kitchen")
    assert (await client.get(KITCHEN, headers=cook)).status_code == 200
    water = product(await catalog(client, owner), "ماء")
    sale = await client.post(
        "/api/v1/sales",
        json={
            "idempotency_key": key(),
            "items": [{"product_id": water["id"], "qty_milli": 1000}],
            "payments": [{"method": "cash", "amount": water["price"]}],
        },
        headers=cook,
    )
    assert sale.status_code == 403


async def test_other_shops_cannot_touch_the_kitchen(client: AsyncClient) -> None:
    a = await signup_tenant(client, name="مطعم أ", business_type="restaurant")
    b = await signup_tenant(client, name="مطعم ب", business_type="restaurant")
    await open_shift(client, a)
    ticket = await _order(client, a)
    assert (await client.get(KITCHEN, headers=b.auth)).json()["items"] == []
    res = await client.post(f"{KITCHEN}/tickets/{ticket['id']}/start", headers=b.auth)
    assert res.status_code == 404


async def test_the_kitchen_can_listen_for_changes(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم البث", business_type="restaurant")
    async with client.stream("GET", f"{KITCHEN}/stream?once=1", headers=s.auth) as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/event-stream")
        first = await res.aiter_lines().__anext__()
    assert first == ": connected"


async def test_the_stream_subscribes_before_it_says_connected() -> None:
    """The screen refreshes on «connected»; a change between that refresh and the subscription
    would be lost, so the server must already be listening when it says so (M10.4 race)."""
    import uuid
    from types import SimpleNamespace

    from app.pos.kitchen import _event_stream

    events: list[str] = []

    class PubSub:
        async def subscribe(self, _: str) -> None:
            events.append("subscribed")

        async def get_message(self, **_: object) -> None:
            return None

        async def aclose(self) -> None:
            events.append("closed")

    redis = SimpleNamespace(pubsub=lambda: PubSub())

    class Req:
        app = SimpleNamespace(state=SimpleNamespace(redis=redis))

        async def is_disconnected(self) -> bool:
            return True

    response = _event_stream(Req(), uuid.uuid4(), once=False)  # type: ignore[arg-type]
    first = await response.body_iterator.__anext__()  # type: ignore[union-attr]
    events.append(f"sent {str(first).strip()}")
    assert events[:2] == ["subscribed", "sent : connected"]


async def test_the_signal_comes_after_the_order_is_saved(
    client: AsyncClient, owner_engine: Any
) -> None:
    """The kitchen refreshes the moment it hears «changed». If the signal went out before the
    order was committed, that refresh would find nothing and wait for the 15 s timer (M10 run:
    the order missed the kitchen on 3 devices)."""
    from types import SimpleNamespace

    from sqlalchemy import text

    s = await signup_tenant(client, name="مطعم الإشارة", business_type="restaurant")
    await open_shift(client, s)
    app = client._transport.app  # type: ignore[attr-defined]
    seen: list[int] = []

    async def publish(_channel: str, _message: str) -> None:
        async with owner_engine.connect() as conn:  # another connection: sees committed rows only
            count = text("select count(*) from tickets where tenant_id = cast(:t as uuid)")
            seen.append(int((await conn.execute(count, {"t": str(s.tenant_id)})).scalar_one()))

    old = app.state.redis
    app.state.redis = SimpleNamespace(publish=publish)
    try:
        await _order(client, s)
    finally:
        app.state.redis = old
    assert seen == [1]
