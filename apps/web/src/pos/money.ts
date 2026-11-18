/**
 * Cart preview totals, the same rules as services/api/app/pos/money.py: integer halalas,
 * quantity in thousandths, tax in basis points, per-line VAT rounded half-up.
 * The server recomputes everything; this only previews.
 */
export interface Line {
  unitPrice: number;
  qtyMilli: number;
  taxBp: number;
  discount?: number;
}

export interface Amounts {
  net: number;
  vat: number;
  gross: number;
}

/** Integer division rounded half away from zero. Inputs stay within safe integers. */
export function roundHalfUp(numerator: number, denominator: number): number {
  const sign = numerator < 0 ? -1 : 1;
  const abs = Math.abs(numerator);
  const q = Math.floor(abs / denominator);
  const r = abs - q * denominator;
  return sign * (q + (2 * r >= denominator ? 1 : 0));
}

export function computeLine(line: Line, inclusive: boolean): Amounts {
  const base = roundHalfUp(line.unitPrice * line.qtyMilli, 1000) - (line.discount ?? 0);
  if (inclusive) {
    const vat = roundHalfUp(base * line.taxBp, 10_000 + line.taxBp);
    return { net: base - vat, vat, gross: base };
  }
  const vat = roundHalfUp(base * line.taxBp, 10_000);
  return { net: base, vat, gross: base + vat };
}

export function computeTotals(lines: Line[], inclusive: boolean): Amounts {
  return lines
    .map((l) => computeLine(l, inclusive))
    .reduce((a, b) => ({ net: a.net + b.net, vat: a.vat + b.vat, gross: a.gross + b.gross }), { net: 0, vat: 0, gross: 0 });
}
