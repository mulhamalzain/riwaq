import { describe, expect, it } from 'vitest';
import { computeLine, computeTotals, roundHalfUp } from './money';
import { matches, normalizeArabic } from './search';

// Same vectors as services/api/tests/test_money.py so client preview == server result.
describe('cart money preview', () => {
  it('rounds half away from zero', () => {
    expect(roundHalfUp(5, 2)).toBe(3);
    expect(roundHalfUp(-5, 2)).toBe(-3);
    expect(roundHalfUp(1, 3)).toBe(0);
  });

  it.each([
    [{ unitPrice: 1150, qtyMilli: 1000, taxBp: 1500 }, true, { net: 1000, vat: 150, gross: 1150 }],
    [{ unitPrice: 1000, qtyMilli: 3000, taxBp: 1500 }, false, { net: 3000, vat: 450, gross: 3450 }],
    [{ unitPrice: 500, qtyMilli: 1000, taxBp: 1500 }, true, { net: 435, vat: 65, gross: 500 }],
    [{ unitPrice: 2000, qtyMilli: 2000, taxBp: 1500, discount: 1000 }, false, { net: 3000, vat: 450, gross: 3450 }],
    [{ unitPrice: 999, qtyMilli: 1000, taxBp: 0 }, true, { net: 999, vat: 0, gross: 999 }],
  ])('line %o inclusive=%s', (line, inclusive, expected) => {
    expect(computeLine(line, inclusive)).toEqual(expected);
  });

  it('matches the server for the cafe test sale (2 lattes + karak)', () => {
    expect(computeTotals([
      { unitPrice: 1600, qtyMilli: 2000, taxBp: 1500 },
      { unitPrice: 500, qtyMilli: 1000, taxBp: 1500 },
    ], true)).toEqual({ net: 3218, vat: 482, gross: 3700 });
  });
});

describe('Arabic search normalization', () => {
  it('unifies letter forms and strips diacritics', () => {
    expect(normalizeArabic('قَهْوَة')).toBe('قهوه');
    expect(normalizeArabic('إسبريسو')).toBe('اسبريسو');
    expect(normalizeArabic('شاي كرك')).toBe('شاي كرك');
  });

  it('finds products regardless of how the name is typed', () => {
    expect(matches('قهوة سعودية', 'قهوه')).toBe(true);
    expect(matches('إسبريسو', 'اسبر')).toBe(true);
    expect(matches('عصير برتقال طازج', 'برتقال')).toBe(true);
    expect(matches('لاتيه', 'شاي')).toBe(false);
    expect(matches('لاتيه', '')).toBe(true);
  });
});
