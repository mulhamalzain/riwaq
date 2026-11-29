"""UX-1.8: product (and any item) images are uploaded, never pasted as links."""

from __future__ import annotations

import io

from httpx import AsyncClient
from PIL import Image

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth
from tests.test_branding import _png

URL = "/api/v1/media"


async def _up(client: AsyncClient, auth: dict[str, str], data: bytes):  # type: ignore[no-untyped-def]
    return await client.post(URL, files={"file": ("a.png", data, "image/png")}, headers=auth)


async def test_image_upload_read_and_use_on_a_product(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل الصور", business_type="grocery")
    res = await _up(client, s.auth, _png((1600, 900)))
    assert res.status_code == 201, res.text
    media = res.json()["id"]
    got = await client.get(f"{URL}/{media}", headers=s.auth)
    assert got.status_code == 200 and got.headers["content-type"] == "image/png"
    assert max(Image.open(io.BytesIO(got.content)).size) <= 1024
    res = await client.post(
        "/api/v1/data/products",
        json={"data": {"name": "تفاح", "price": 100, "image": media}},
        headers=s.auth,
    )
    assert res.status_code == 201 and res.json()["data"]["image"] == media
    cat = (await client.get("/api/v1/catalog", headers=s.auth)).json()
    assert next(p for p in cat["products"] if p["name"] == "تفاح")["image"] == media


async def test_phone_photos_keep_their_orientation(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="محل الجوال", business_type="grocery")
    exif = Image.Exif()
    exif[0x0112] = 6  # «rotate 90»: how phones store upright photos
    out = io.BytesIO()
    Image.new("RGB", (400, 200), (10, 20, 30)).save(out, format="JPEG", exif=exif)
    media = (await _up(client, s.auth, out.getvalue())).json()["id"]
    got = await client.get(f"{URL}/{media}", headers=s.auth)
    assert Image.open(io.BytesIO(got.content)).size == (200, 400)


async def test_bad_files_permissions_and_isolation(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="محل أ", business_type="grocery")
    b = await signup_tenant(client, name="محل ب", business_type="grocery")
    bad = await _up(client, a.auth, b"<svg onload=alert(1)>")
    assert bad.status_code == 422 and bad.json()["code"] == "IMAGE_INVALID"
    big = await _up(client, a.auth, b"0" * (5 * 1024 * 1024 + 1))
    assert big.status_code == 413
    media = (await _up(client, a.auth, _png())).json()["id"]
    assert (await client.get(f"{URL}/{media}", headers=b.auth)).status_code == 404
    accountant = await _staff_auth(client, sms, a, "accountant")
    assert (await _up(client, accountant, _png())).status_code == 403
    assert (await client.get(f"{URL}/{media}")).status_code == 401
