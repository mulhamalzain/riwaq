import { beforeEach, describe, expect, it } from 'vitest';
import type { Product } from './api';
import { useCart } from './cart';
import { ScanDetector, formatKilos, parseKilos } from './weigh';

// M9.5a (PRD 13.2, 15): a barcode reader types fast and ends with Enter; a person types slowly.
describe('barcode reader detection', () => {
  const feed = (d: ScanDetector, keys: string[], gap: number, start = 1000) =>
    keys.map((k, i) => d.feed(k, start + i * gap)).at(-1);

  it('reads a fast burst that ends with Enter', () => {
    expect(feed(new ScanDetector(), [...'6281000000011', 'Enter'], 8)).toBe('6281000000011');
  });

  it('ignores slow typing and short bursts', () => {
    expect(feed(new ScanDetector(), [...'6281000000011', 'Enter'], 120)).toBeNull();
    expect(feed(new ScanDetector(), [...'12', 'Enter'], 5)).toBeNull();
  });

  it('starts over after a pause', () => {
    const d = new ScanDetector();
    feed(d, [...'999'], 5, 0);
    expect(feed(d, [...'12345678', 'Enter'], 5, 5000)).toBe('12345678');
  });
});

describe('weight in kilos', () => {
  it('reads kilos as grams, with Arabic digits and comma', () => {
    expect(parseKilos('1.25')).toBe(1250);
    expect(parseKilos('1,5')).toBe(1500);
    expect(parseKilos('١٫٢٥')).toBe(1250);
    expect(parseKilos(' 0.5 ')).toBe(500);
  });

  it('refuses empty, zero, too heavy or finer than a gram', () => {
    for (const bad of ['', '0', '-1', 'abc', '1001', '0.0005']) expect(parseKilos(bad)).toBeNull();
  });

  it('shows grams as kilos with three decimals', () => {
    expect(formatKilos(1250)).toBe('1.250');
    expect(formatKilos(500)).toBe('0.500');
  });
});

describe('cart with weighed goods', () => {
  const tomato: Product = {
    id: 't', name: 'طماطم', price: 500, tax_bp: 1500, kind: 'weighed', category_id: null,
    barcode: null, available: true, image: null,
  } as unknown as Product;
  beforeEach(() => useCart.getState().reset());

  it('sets the weight instead of adding pieces', () => {
    useCart.getState().add(tomato, 1250);
    useCart.getState().add(tomato, 800);
    expect(useCart.getState().lines.map((l) => l.qtyMilli)).toEqual([800]);
  });
});
