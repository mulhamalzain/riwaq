import { describe, expect, it } from 'vitest';
import { couponOff } from './money';

// M12.4: the same rule as services/api/app/pos/coupons.py (apply): the discount is spread over
// the lines as line discounts; the result is what the server will charge.
describe('couponOff', () => {
  const latte = { unitPrice: 1600, qtyMilli: 2000, taxBp: 1500 };
  const water = { unitPrice: 300, qtyMilli: 1000, taxBp: 1500 };

  it('takes a percent of each line, rounded half-up', () => {
    expect(couponOff([latte], { kind: 'percent', value: 10 }, true)).toBe(320);
    expect(couponOff([{ ...water, qtyMilli: 1000 }], { kind: 'percent', value: 15 }, true)).toBe(45);
  });

  it('spreads an amount over the lines and never goes below zero', () => {
    expect(couponOff([latte, water], { kind: 'amount', value: 500 }, true)).toBe(500);
    expect(couponOff([water], { kind: 'amount', value: 1000 }, true)).toBe(300);
  });

  it('counts VAT when prices do not include it', () => {
    // 10% of 32.00 before VAT = 3.20, so the customer saves 3.68 with VAT.
    expect(couponOff([latte], { kind: 'percent', value: 10 }, false)).toBe(368);
  });

  it('leaves a line already free alone', () => {
    expect(couponOff([{ ...water, discount: 300 }, latte], { kind: 'amount', value: 100 }, true)).toBe(100);
  });
});
