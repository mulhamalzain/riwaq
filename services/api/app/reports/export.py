"""CSV (UTF-8 BOM + formula-injection guard) and Arabic RTL PDF export (M14.2, PRD 13.9-13.10)."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import arabic_reshaper  # type: ignore[import-untyped]
from bidi.algorithm import get_display  # type: ignore[import-untyped]
from fpdf import FPDF

FONT_PATH = Path(__file__).resolve().parent / "fonts" / "IBMPlexSansArabic-Regular.ttf"
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: str) -> str:
    if value and value[0] in _FORMULA_PREFIXES:
        return f"'{value}"
    return value


def export_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow([_safe_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([_safe_csv_cell(cell) for cell in row])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _ar(text_value: str) -> str:
    if not text_value:
        return ""
    reshaped = arabic_reshaper.reshape(text_value)
    return str(get_display(reshaped))


def export_pdf(
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[str]],
    summary_lines: list[str] | None = None,
) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_font("RiwaqArabic", "", str(FONT_PATH))
    pdf.add_page()

    pdf.set_font("RiwaqArabic", size=16)
    pdf.cell(0, 10, _ar(title), align="R", new_x="LMARGIN", new_y="NEXT")

    if subtitle:
        pdf.set_font("RiwaqArabic", size=10)
        pdf.cell(0, 7, _ar(subtitle), align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(3)
    if summary_lines:
        pdf.set_font("RiwaqArabic", size=11)
        for line in summary_lines:
            pdf.cell(0, 7, _ar(line), align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

    if headers:
        col_count = len(headers)
        usable_w = pdf.w - pdf.l_margin - pdf.r_margin
        col_w = usable_w / col_count
        rtl_headers = list(reversed(headers))

        pdf.set_fill_color(231, 242, 239)
        pdf.set_font("RiwaqArabic", size=10)
        for h in rtl_headers:
            pdf.cell(col_w, 8, _ar(h), border=1, align="R", fill=True)
        pdf.ln()

        pdf.set_font("RiwaqArabic", size=9)
        for row in rows:
            rtl_row = list(reversed(row))
            for cell in rtl_row:
                pdf.cell(col_w, 8, _ar(cell[:48]), border=1, align="R")
            pdf.ln()

    return bytes(pdf.output())
