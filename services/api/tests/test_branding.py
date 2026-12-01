"""M7.7g (PRD 9.4, 14): shop logo upload. Images only, 5 MB max, always re-encoded (strips
metadata and anything hidden in the file), stored under t/{tenant_id}/, per-tenant access."""

from __future__ import annotations

import io

from httpx import AsyncClient
from PIL import Image

from tests.api_helpers import FakeSms, signup_tenant
from tests.test_ai_api import _staff_auth

URL = "/api/v1/branding/logo"


def _png(size: tuple[int, int] = (1200, 600), exif: bool = False) -> bytes:
    img = Image.new("RGB", size, (15, 90, 80))
    out = io.BytesIO()
    if exif:
        data = Image.Exif()
        data[0x010E] = "secret-gps-like-metadata"  # ImageDescription
        img.save(out, format="JPEG", exif=data)
    else:
        img.save(out, format="PNG")
    return out.getvalue()


async def _upload(client: AsyncClient, auth: dict[str, str], data: bytes, name: str, ctype: str):  # type: ignore[no-untyped-def]
    return await client.post(URL, files={"file": (name, data, ctype)}, headers=auth)


async def test_logo_is_reencoded_resized_and_stripped(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الشعار", business_type="cafe")
    assert (await client.get(URL, headers=s.auth)).status_code == 204
    res = await _upload(client, s.auth, _png(exif=True), "logo.jpg", "image/jpeg")
    assert res.status_code == 200, res.text
    got = await client.get(URL, headers=s.auth)
    assert got.status_code == 200
    assert got.headers["content-type"] == "image/png"
    img = Image.open(io.BytesIO(got.content))
    assert img.format == "PNG"
    assert max(img.size) <= 512
    assert b"secret-gps-like-metadata" not in got.content
    assert (await client.delete(URL, headers=s.auth)).status_code == 204
    assert (await client.get(URL, headers=s.auth)).status_code == 204


async def test_logo_rejects_what_is_not_a_safe_image(client: AsyncClient) -> None:
    s = await signup_tenant(client, name="مقهى الرفض", business_type="cafe")
    fake = await _upload(client, s.auth, b"<?php echo 1; ?>", "logo.png", "image/png")
    assert fake.status_code == 422
    assert fake.json()["code"] == "LOGO_INVALID"
    good = _png()
    at = good.find(b"IDAT")
    crc = at + 4 + int.from_bytes(good[at - 4 : at], "big")
    corrupt = good[:crc] + bytes(4) + good[crc + 4 :]  # valid PNG with a wrong IDAT checksum
    res = await _upload(client, s.auth, corrupt, "broken.png", "image/png")
    assert res.status_code == 422, res.text
    assert res.json()["code"] == "LOGO_INVALID"
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert (await _upload(client, s.auth, svg, "logo.svg", "image/svg+xml")).status_code == 422
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (5 * 1024 * 1024 + 1)
    res = await _upload(client, s.auth, big, "big.png", "image/png")
    assert res.status_code == 413
    assert res.json()["code"] == "LOGO_TOO_BIG"
    assert (await client.get(URL, headers=s.auth)).status_code == 204


async def test_logo_permissions_and_tenant_isolation(client: AsyncClient, sms: FakeSms) -> None:
    a = await signup_tenant(client, name="مقهى أ", business_type="cafe")
    b = await signup_tenant(client, name="مقهى ب", business_type="cafe")
    assert (await _upload(client, a.auth, _png(), "a.png", "image/png")).status_code == 200
    other = await client.get(URL, headers=b.auth)
    assert (other.status_code, other.content) == (204, b"")  # never another shop's logo
    cashier = await _staff_auth(client, sms, a, "cashier")
    assert (await client.get(URL, headers=cashier)).status_code == 200  # receipts show it
    assert (await _upload(client, cashier, _png(), "c.png", "image/png")).status_code == 403
    assert (await client.delete(URL, headers=cashier)).status_code == 403
