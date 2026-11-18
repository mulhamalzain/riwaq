"""VAT per line with half-up rounding to the halala (PRD 8.2, 14.2)."""

import pytest

from app.pos.money import Line, compute_line, compute_totals, round_half_up


def test_round_half_up_on_exact_halves() -> None:
    assert round_half_up(5, 2) == 3  # 2.5 -> 3
    assert round_half_up(-5, 2) == -3
    assert round_half_up(4, 2) == 2
    assert round_half_up(1, 3) == 0


def test_inclusive_price_extracts_vat() -> None:
    # 11.50 SAR including 15% VAT -> net 10.00, VAT 1.50
    r = compute_line(Line(unit_price=1150, qty_milli=1000, tax_bp=1500), inclusive=True)
    assert (r.net, r.vat, r.gross) == (1000, 150, 1150)


def test_exclusive_price_adds_vat() -> None:
    r = compute_line(Line(unit_price=1000, qty_milli=3000, tax_bp=1500), inclusive=False)
    assert (r.net, r.vat, r.gross) == (3000, 450, 3450)


def test_inclusive_rounding_case() -> None:
    # 5.00 incl: vat = 500*15/115 = 65.217 -> 65; net 435
    r = compute_line(Line(unit_price=500, qty_milli=1000, tax_bp=1500), inclusive=True)
    assert (r.net, r.vat, r.gross) == (435, 65, 500)


def test_discount_reduces_taxable_amount() -> None:
    r = compute_line(
        Line(unit_price=2000, qty_milli=2000, tax_bp=1500, discount=1000), inclusive=False
    )
    assert (r.net, r.vat, r.gross) == (3000, 450, 3450)


def test_weighted_quantity_rounds_line_amount() -> None:
    # 0.375 kg at 40.00/kg incl -> 15.00
    r = compute_line(Line(unit_price=4000, qty_milli=375, tax_bp=1500), inclusive=True)
    assert r.gross == 1500
    assert r.net + r.vat == r.gross


def test_zero_rated_line() -> None:
    r = compute_line(Line(unit_price=999, qty_milli=1000, tax_bp=0), inclusive=True)
    assert (r.net, r.vat, r.gross) == (999, 0, 999)


def test_totals_are_sums_of_lines() -> None:
    lines = [Line(1150, 1000, 1500), Line(500, 2000, 1500), Line(300, 1000, 0)]
    t = compute_totals(lines, inclusive=True)
    per_line = [compute_line(line, inclusive=True) for line in lines]
    assert t.net == sum(r.net for r in per_line)
    assert t.vat == sum(r.vat for r in per_line)
    assert t.gross == t.net + t.vat == 1150 + 1000 + 300


@pytest.mark.parametrize(
    "bad",
    [
        Line(-1, 1000, 1500),
        Line(100, 0, 1500),
        Line(100, 1000, -5),
        Line(100, 1000, 1500, discount=200),
    ],
)
def test_invalid_lines_rejected(bad: Line) -> None:
    with pytest.raises(ValueError):
        compute_line(bad, inclusive=True)
