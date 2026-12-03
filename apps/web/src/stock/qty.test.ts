import { describe, expect, it } from 'vitest';
import { formatQty, moveBody, parseQty } from './qty';

describe('stock quantities (M11.1)', () => {
  it('reads whole pieces, or kilos for goods sold by weight', () => {
    expect(parseQty('12', false)).toBe(12000);
    expect(parseQty('١٢', false)).toBe(12000);
    expect(parseQty('1.5', false)).toBeNull();
    expect(parseQty('0', false)).toBeNull();
    expect(parseQty('2.25', true)).toBe(2250);
  });

  it('shows pieces as a whole number and weight in kilos, also below zero', () => {
    expect(formatQty(7000, false)).toBe('7');
    expect(formatQty(-2000, false)).toBe('-2');
    expect(formatQty(1250, true)).toBe('1.250');
    expect(formatQty(-500, true)).toBe('-0.500');
  });

  it('turns the chosen action into a movement; a decrease is negative', () => {
    expect(moveBody('p1', 'receive', 3000, '')).toEqual({ product_id: 'p1', kind: 'receive', qty_milli: 3000 });
    expect(moveBody('p1', 'decrease', 2000, ' تالف ')).toEqual({ product_id: 'p1', kind: 'adjust', qty_milli: -2000, reason: 'تالف' });
    expect(moveBody('p1', 'increase', 1000, 'جرد')).toEqual({ product_id: 'p1', kind: 'adjust', qty_milli: 1000, reason: 'جرد' });
    // M11.2: waste is sent as a positive amount; the server takes it out of stock.
    expect(moveBody('p1', 'waste', 2000, 'انتهت صلاحيته')).toEqual({ product_id: 'p1', kind: 'waste', qty_milli: 2000, reason: 'انتهت صلاحيته' });
  });
});
