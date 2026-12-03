"""M10.3 (PRD 13.8 «شاشة حالة الطلبات»): a screen for customers shows order numbers «قيد التحضير»
and «جاهز», read-only, for any member of the shop (a screen in the shop runs with any staff
account), and hears about changes from the same stream as the kitchen."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_kitchen import _order
from tests.test_pos_api import open_shift

STATUS = "/api/v1/orders/status"


async def test_numbers_move_from_preparing_to_ready(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مطعم الحالة", business_type="restaurant")
    await open_shift(client, s)
    assert (await client.get(STATUS, headers=s.auth)).json() == {"preparing": [], "ready": []}
    ticket = await _order(client, s)
    assert (await client.get(STATUS, headers=s.auth)).json() == {"preparing": [1], "ready": []}
    await client.post(f"/api/v1/kitchen/tickets/{ticket['id']}/ready", headers=s.auth)
    assert (await client.get(STATUS, headers=s.auth)).json() == {"preparing": [], "ready": [1]}
    await client.post(f"/api/v1/kitchen/tickets/{ticket['id']}/served", headers=s.auth)
    assert (await client.get(STATUS, headers=s.auth)).json() == {"preparing": [], "ready": []}


async def test_any_member_can_show_it_and_other_shops_see_nothing(
    client: AsyncClient, sms: FakeSms
) -> None:
    a = await signup_tenant(client, name="مطعم أ", business_type="restaurant")
    b = await signup_tenant(client, name="مطعم ب", business_type="restaurant")
    await open_shift(client, a)
    await _order(client, a)
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.get(STATUS, headers=cashier)).json()["preparing"] == [1]
    assert (await client.get(STATUS, headers=b.auth)).json() == {"preparing": [], "ready": []}
    async with client.stream("GET", f"{STATUS}/stream?once=1", headers=cashier) as res:
        assert res.headers["content-type"].startswith("text/event-stream")
