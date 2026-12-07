"""M11.11: the owner creates and manages branches: name, address, working hours, and turning a
branch off. A stopped branch takes no sales and no transfers; the last working branch cannot be
stopped."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product

BRANCHES = "/api/v1/branches"


async def test_create_edit_hours_and_stop(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الفروع", business_type="grocery")
    main = (await client.get(BRANCHES, headers=s.auth)).json()["items"][0]
    assert (main["active"], main["opens"], main["closes"]) == (True, None, None)

    made = await client.post(
        BRANCHES,
        json={"name": "فرع الشمال", "address": "حي النرجس", "opens": "08:00", "closes": "23:30"},
        headers=s.auth,
    )
    assert made.status_code == 201, made.text
    north = made.json()
    assert (north["opens"], north["closes"], north["active"]) == ("08:00", "23:30", True)
    bad = await client.patch(f"{BRANCHES}/{north['id']}", json={"opens": "25:00"}, headers=s.auth)
    assert bad.status_code == 422

    stopped = await client.patch(
        f"{BRANCHES}/{north['id']}", json={"active": False}, headers=s.auth
    )
    assert stopped.status_code == 200, stopped.text
    assert stopped.json()["active"] is False
    listed = (await client.get(BRANCHES, headers=s.auth)).json()["items"]
    assert [(b["name"], b["active"]) for b in listed] == [
        ("الفرع الرئيسي", True),
        ("فرع الشمال", False),
    ]

    milk = product(await catalog(client, s), "حليب لتر")["id"]
    moved = await client.post(
        "/api/v1/transfers",
        json={
            "from_branch_id": main["id"],
            "to_branch_id": north["id"],
            "lines": [{"product_id": milk, "qty_milli": 1000}],
        },
        headers=s.auth,
    )
    assert (moved.status_code, moved.json()["message"]) == (422, "هذا الفرع متوقف. شغّله أولًا.")

    last = await client.patch(f"{BRANCHES}/{main['id']}", json={"active": False}, headers=s.auth)
    assert (last.status_code, last.json()["message"]) == (422, "لا يمكن إيقاف آخر فرع يعمل.")


async def test_branch_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    main = (await client.get(BRANCHES, headers=a.auth)).json()["items"][0]
    res = await client.patch(f"{BRANCHES}/{main['id']}", json={"active": False}, headers=b.auth)
    assert res.status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    res = await client.post(BRANCHES, json={"name": "فرع"}, headers=cashier)
    assert res.status_code == 403
