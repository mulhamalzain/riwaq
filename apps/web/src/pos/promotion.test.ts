import { describe, expect, it } from 'vitest';
import { bestPromotion, offlineNeedsManager, pricedCart, promotionOff, promotionRunning, type LivePromotion } from './promotions';

// M12.a: the same rules as services/api/app/pos/promotions.py (running, fits, line_off). The till
// picks the promotion; the server checks it and charges the same amount.
const base: LivePromotion = {
  id: 'p1', name: 'خصم', kind: 'percent', value: 20, product_id: null, category_id: null,
  starts_on: null, ends_on: null, start_time: null, end_time: null,
};
const latte = { id: 'latte', category_id: 'hot' };
const line = { unitPrice: 1600, qtyMilli: 2000, taxBp: 1500 };
// 2026-12-15 16:00 in Riyadh (UTC+3).
const at = (utc: string) => new Date(`2026-12-15T${utc}:00Z`);

describe('promotionOff', () => {
  it('takes a percent of what is left of the line', () => {
    expect(promotionOff(line, base)).toBe(640);
    expect(promotionOff({ ...line, discount: 1600 }, base)).toBe(320);
  });

  it('takes an amount per piece and never below zero', () => {
    expect(promotionOff(line, { ...base, kind: 'amount', value: 300 })).toBe(600);
    expect(promotionOff(line, { ...base, kind: 'amount', value: 100_000 })).toBe(3200);
  });
});

describe('promotionRunning', () => {
  it('follows the daily hours in Riyadh time', () => {
    const happy = { ...base, start_time: '15:00', end_time: '17:00' };
    expect(promotionRunning(happy, at('13:00'))).toBe(true);
    expect(promotionRunning(happy, at('14:30'))).toBe(false);
    expect(promotionRunning(happy, at('11:59'))).toBe(false);
  });

  it('handles hours that cross midnight', () => {
    const night = { ...base, start_time: '22:00', end_time: '02:00' };
    expect(promotionRunning(night, at('20:00'))).toBe(true); // 23:00
    expect(promotionRunning(night, at('22:30'))).toBe(true); // 01:30 next day
    expect(promotionRunning(night, at('23:30'))).toBe(false); // 02:30
  });

  it('follows the first and last day', () => {
    expect(promotionRunning({ ...base, ends_on: '2026-12-14' }, at('13:00'))).toBe(false);
    expect(promotionRunning({ ...base, starts_on: '2026-12-16' }, at('13:00'))).toBe(false);
    expect(promotionRunning({ ...base, starts_on: '2026-12-15', ends_on: '2026-12-15' }, at('13:00'))).toBe(true);
    // 22:30 UTC on the 14th is already the 15th in Riyadh.
    expect(promotionRunning({ ...base, starts_on: '2026-12-15' }, new Date('2026-12-14T22:30:00Z'))).toBe(true);
  });
});

describe('bestPromotion', () => {
  it('picks the running promotion that fits and takes the most', () => {
    const all = { ...base, id: 'all', value: 10 };
    const mine = { ...base, id: 'mine', value: 20, product_id: 'latte' };
    const cold = { ...base, id: 'cold', value: 50, category_id: 'cold' };
    const later = { ...base, id: 'later', value: 90, start_time: '20:00', end_time: '21:00' };
    expect(bestPromotion(latte, line, [all, mine, cold, later], at('13:00'))?.promotion.id).toBe('mine');
    expect(bestPromotion(latte, line, [all, cold], at('13:00'))?.off).toBe(320);
    expect(bestPromotion(latte, line, [cold, later], at('13:00'))).toBeNull();
  });
});

describe('pricedCart', () => {
  it('takes the promotion after a free stamp-card unit, as the server does', () => {
    const cart = [{ product: { ...latte, price: 1600, tax_bp: 1500 }, qtyMilli: 2000 }];
    const [plain] = pricedCart(cart, [base], at('13:00'), true);
    expect([plain.line.discount, plain.saved, plain.promotion?.id]).toEqual([640, 640, 'p1']);
    const [freed] = pricedCart(cart, [base], at('13:00'), true, () => 1600);
    expect([freed.line.discount, freed.saved]).toEqual([1920, 320]);
    const [none] = pricedCart(cart, [], at('13:00'), true);
    expect([none.line.discount, none.promotion]).toEqual([0, null]);
  });
});

describe('offlineNeedsManager (M12.12)', () => {
  it('is true only for an hours promotion and a user without the permission', () => {
    const line = { unitPrice: 1600, qtyMilli: 1000, taxBp: 1500 };
    const hours = { line, saved: 320, promotion: { ...base, start_time: '15:00', end_time: '17:00' } };
    const allDay = { line, saved: 320, promotion: base };
    expect(offlineNeedsManager([hours], ['pos.sell'])).toBe(true);
    expect(offlineNeedsManager([hours], ['pos.sell', 'pos.offline_promotions'])).toBe(false);
    expect(offlineNeedsManager([allDay], ['pos.sell'])).toBe(false);
    expect(offlineNeedsManager([{ line, saved: 0, promotion: null }], [])).toBe(false);
  });
});
