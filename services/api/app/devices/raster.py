"""Arabic ESC/POS 1-bit raster receipt renderer (58mm / 80mm)."""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import arabic_reshaper  # type: ignore[import-untyped]
import segno
from bidi.algorithm import get_display  # type: ignore[import-untyped]
from PIL import Image, ImageDraw, ImageFont

FONT_PATH = (
    Path(__file__).resolve().parents[1] / "reports" / "fonts" / "IBMPlexSansArabic-Regular.ttf"
)


def _ar(text: str) -> str:
    if not text:
        return ""
    return str(get_display(arabic_reshaper.reshape(text)))


@dataclass(frozen=True)
class ReceiptLine:
    name: str
    qty_label: str
    total_label: str


@dataclass(frozen=True)
class ReceiptRenderData:
    shop_name: str
    branch_name: str
    vat_number: str
    invoice_number: str
    issued_at: str
    lines: list[ReceiptLine]
    subtotal_label: str
    vat_label: str
    total_label: str
    qr_payload: str = ""
    footer: str = ""


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_PATH), size=size)


def render_receipt_bitmap(
    data: ReceiptRenderData,
    *,
    paper_width_mm: Literal[58, 80] = 80,
) -> Image.Image:
    width = 384 if paper_width_mm == 58 else 576
    pad = 16 if paper_width_mm == 58 else 24
    f_title = _font(24 if paper_width_mm == 58 else 30)
    f_body = _font(16 if paper_width_mm == 58 else 20)
    f_small = _font(14 if paper_width_mm == 58 else 18)

    qr_img: Image.Image | None = None
    if data.qr_payload:
        qr = segno.make(data.qr_payload, error="m")
        buf = io.BytesIO()
        qr.save(buf, kind="png", scale=4 if paper_width_mm == 58 else 5, border=2)
        buf.seek(0)
        qr_img = Image.open(buf).convert("L")

    # Estimate height generously and crop cleanly at the end
    est_height = 420 + len(data.lines) * 44 + (qr_img.height + 24 if qr_img else 0)
    canvas = Image.new("L", (width, est_height), 255)
    draw = ImageDraw.Draw(canvas)

    y = 18

    def draw_center(text: str, font: ImageFont.FreeTypeFont, gap: int = 8) -> None:
        nonlocal y
        shaped = _ar(text)
        bbox = draw.textbbox((0, 0), shaped, font=font)
        tw = int(bbox[2] - bbox[0])
        th = int(bbox[3] - bbox[1])
        draw.text(((width - tw) // 2, y), shaped, fill=0, font=font)
        y += th + gap

    def draw_pair(
        right_text: str, left_text: str, font: ImageFont.FreeTypeFont, gap: int = 8
    ) -> None:
        nonlocal y
        r_shaped = _ar(right_text)
        l_shaped = _ar(left_text)
        rb = draw.textbbox((0, 0), r_shaped, font=font)
        lb = draw.textbbox((0, 0), l_shaped, font=font)
        rw, rh = int(rb[2] - rb[0]), int(rb[3] - rb[1])
        lh = int(lb[3] - lb[1])
        draw.text((width - pad - rw, y), r_shaped, fill=0, font=font)
        draw.text((pad, y), l_shaped, fill=0, font=font)
        y += max(rh, lh) + gap

    def draw_rule() -> None:
        nonlocal y
        y += 4
        draw.line([(pad, y), (width - pad, y)], fill=0, width=2)
        y += 12

    draw_center(data.shop_name, f_title, gap=10)
    if data.branch_name:
        draw_center(data.branch_name, f_small, gap=6)
    if data.vat_number:
        draw_center(f"الرقم الضريبي: {data.vat_number}", f_small, gap=6)
    draw_pair(f"فاتورة: {data.invoice_number}", data.issued_at, f_small, gap=8)
    draw_rule()

    for line in data.lines:
        draw_pair(f"{line.name} × {line.qty_label}", line.total_label, f_body, gap=10)

    draw_rule()
    draw_pair("المجموع قبل الضريبة", data.subtotal_label, f_small, gap=6)
    draw_pair("ضريبة القيمة المضافة (15%)", data.vat_label, f_small, gap=8)
    draw_pair("الإجمالي", data.total_label, f_title, gap=14)

    if qr_img is not None:
        qx = (width - qr_img.width) // 2
        canvas.paste(qr_img, (qx, y))
        y += qr_img.height + 14

    if data.footer:
        draw_center(data.footer, f_small, gap=12)

    y += 14
    cropped = canvas.crop((0, 0, width, min(y, est_height)))
    return cropped.convert("1")


def to_escpos_raster_bytes(img: Image.Image) -> bytes:
    """Encode a 1-bit PIL image into ESC/POS GS v 0 raster command + cut."""
    mono = img.convert("1")
    w, h = mono.size
    width_bytes = (w + 7) // 8
    pixels = mono.load()
    assert pixels is not None
    data = bytearray()
    for row in range(h):
        for bx in range(width_bytes):
            byte = 0
            for bit in range(8):
                x = bx * 8 + bit
                if x < w and pixels[x, row] == 0:
                    byte |= 1 << (7 - bit)
            data.append(byte)
    x_l = width_bytes & 0xFF
    x_h = (width_bytes >> 8) & 0xFF
    y_l = h & 0xFF
    y_h = (h >> 8) & 0xFF
    header = bytes([0x1D, 0x76, 0x30, 0x00, x_l, x_h, y_l, y_h])
    cut = b"\x1b\x64\x03\x1d\x56\x42\x00"
    return header + bytes(data) + cut


def bitmap_to_png_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")
