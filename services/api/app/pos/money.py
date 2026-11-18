"""Money and VAT (PRD 8.2): integer halalas, quantities in thousandths (weights), tax rates
in basis points. VAT is computed per line and rounded half-up to the halala; invoice totals
are the sums of the lines."""

from __future__ import annotations

from dataclasses import dataclass


def round_half_up(numerator: int, denominator: int) -> int:
    """Integer division rounded half away from zero (no floats anywhere)."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    sign = -1 if numerator < 0 else 1
    q, r = divmod(abs(numerator), denominator)
    return sign * (q + (1 if 2 * r >= denominator else 0))


@dataclass(frozen=True)
class Line:
    unit_price: int  # halalas per unit (or per kg for weighed goods)
    qty_milli: int  # quantity x 1000 (1 item = 1000; 0.375 kg = 375)
    tax_bp: int  # 1500 = 15%
    discount: int = 0  # halalas off this line, in the same terms as unit_price


@dataclass(frozen=True)
class LineAmounts:
    net: int
    vat: int
    gross: int


def compute_line(line: Line, *, inclusive: bool) -> LineAmounts:
    if line.unit_price < 0 or line.qty_milli <= 0 or line.tax_bp < 0 or line.discount < 0:
        raise ValueError("invalid line")
    base = round_half_up(line.unit_price * line.qty_milli, 1000) - line.discount
    if base < 0:
        raise ValueError("discount exceeds line amount")
    if inclusive:
        vat = round_half_up(base * line.tax_bp, 10_000 + line.tax_bp)
        return LineAmounts(net=base - vat, vat=vat, gross=base)
    vat = round_half_up(base * line.tax_bp, 10_000)
    return LineAmounts(net=base, vat=vat, gross=base + vat)


def compute_totals(lines: list[Line], *, inclusive: bool) -> LineAmounts:
    parts = [compute_line(line, inclusive=inclusive) for line in lines]
    return LineAmounts(
        net=sum(p.net for p in parts),
        vat=sum(p.vat for p in parts),
        gross=sum(p.gross for p in parts),
    )
