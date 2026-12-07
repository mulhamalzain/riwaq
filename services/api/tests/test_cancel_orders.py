"""M11.12: a purchase order or a transfer can be cancelled before it is received, with a reason.
A cancelled order no longer counts in what is owed to the supplier (an order with a payment
cannot be cancelled); a transfer cancelled after sending puts the goods back in the sender."""

from __future__ import annotations

from httpx import AsyncClient

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_pos_api import catalog, product
from tests.test_purchases import PURCHASES, SUPPLIERS, _supplier
from tests.test_transfers import TRANSFERS, _branches, _qty


async def test_cancel_purchase_before_receipt(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة الإلغاء", business_type="grocery")
    supplier = await _supplier(client, s)
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    body = {
        "supplier_id": supplier,
        "lines": [{"product_id": milk, "qty_milli": 5000, "unit_cost": 500}],
    }
    order = (await client.post(PURCHASES, json=body, headers=s.auth)).json()
    no_reason = await client.post(
        f"{PURCHASES}/{order['id']}/cancel", json={"reason": " "}, headers=s.auth
    )
    assert (no_reason.status_code, no_reason.json()["message"]) == (422, "اكتب سبب الإلغاء.")
    done = await client.post(
        f"{PURCHASES}/{order['id']}/cancel", json={"reason": "المورّد لم يؤكد"}, headers=s.auth
    )
    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["cancel_reason"]) == ("cancelled", "المورّد لم يؤكد")
    owed = (await client.get(SUPPLIERS, headers=s.auth)).json()["items"][0]["owed"]
    assert owed == 0

    received = (await client.post(PURCHASES, json=body, headers=s.auth)).json()
    await client.post(
        f"{PURCHASES}/{received['id']}/receive",
        json={"lines": [{"product_id": milk, "qty_milli": 1000}]},
        headers=s.auth,
    )
    late = await client.post(
        f"{PURCHASES}/{received['id']}/cancel", json={"reason": "تأخر"}, headers=s.auth
    )
    assert (late.status_code, late.json()["message"]) == (
        409,
        "استُلم جزء من هذا الطلب. لا يمكن إلغاؤه.",
    )

    paid = (await client.post(PURCHASES, json=body, headers=s.auth)).json()
    await client.post(f"{PURCHASES}/{paid['id']}/payments", json={"amount": 100}, headers=s.auth)
    refused = await client.post(
        f"{PURCHASES}/{paid['id']}/cancel", json={"reason": "خطأ"}, headers=s.auth
    )
    assert (refused.status_code, refused.json()["message"]) == (
        409,
        "سُجّلت دفعة لهذا الطلب. لا يمكن إلغاؤه.",
    )


async def test_cancel_sent_transfer_returns_goods(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="بقالة إلغاء التحويل", business_type="grocery")
    main, north = await _branches(client, s)
    milk = product(await catalog(client, s), "حليب لتر")["id"]
    await client.post(
        "/api/v1/stock/moves",
        json={"product_id": milk, "kind": "receive", "qty_milli": 10000, "branch_id": main},
        headers=s.auth,
    )
    body = {
        "from_branch_id": main,
        "to_branch_id": north,
        "lines": [{"product_id": milk, "qty_milli": 4000}],
    }
    transfer = (await client.post(TRANSFERS, json=body, headers=s.auth)).json()
    await client.post(f"{TRANSFERS}/{transfer['id']}/send", headers=s.auth)
    assert await _qty(client, s, main, "حليب لتر") == 6000
    done = await client.post(
        f"{TRANSFERS}/{transfer['id']}/cancel", json={"reason": "السيارة لم تتحرك"}, headers=s.auth
    )
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "cancelled"
    assert await _qty(client, s, main, "حليب لتر") == 10000

    other = (await client.post(TRANSFERS, json=body, headers=s.auth)).json()
    await client.post(f"{TRANSFERS}/{other['id']}/send", headers=s.auth)
    await client.post(f"{TRANSFERS}/{other['id']}/receive", json={}, headers=s.auth)
    late = await client.post(
        f"{TRANSFERS}/{other['id']}/cancel", json={"reason": "خطأ"}, headers=s.auth
    )
    assert late.status_code == 409


async def test_cancel_rights_and_other_shops(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="بقالة أ", business_type="grocery")
    b = await signup_tenant(client, name="بقالة ب", business_type="grocery")
    supplier = await _supplier(client, a)
    milk = product(await catalog(client, a), "حليب لتر")["id"]
    body = {
        "supplier_id": supplier,
        "lines": [{"product_id": milk, "qty_milli": 1000, "unit_cost": 100}],
    }
    order = (await client.post(PURCHASES, json=body, headers=a.auth)).json()
    reason = {"reason": "خطأ"}
    assert (
        await client.post(f"{PURCHASES}/{order['id']}/cancel", json=reason, headers=b.auth)
    ).status_code == 404
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (
        await client.post(f"{PURCHASES}/{order['id']}/cancel", json=reason, headers=cashier)
    ).status_code == 403
