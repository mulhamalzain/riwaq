import type { TenantConfig } from '@riwaq/config-schema';
import { describe, expect, it } from 'vitest';
import { orderCategories, posLayout } from './layout';

const cfg = (pos?: TenantConfig['pos']) => ({ pos }) as unknown as TenantConfig;
const cats = [
  { id: 'a', name: 'حار' },
  { id: 'b', name: 'بارد' },
  { id: 'c', name: 'حلى' },
];

describe('cashier layout from the published config (M7.7a)', () => {
  it('defaults: medium cards and every payment method', () => {
    expect(posLayout(cfg())).toEqual({ cardSize: 'medium', paymentMethods: ['cash', 'card', 'transfer'], categoryOrder: [] });
    expect(posLayout(undefined)).toEqual(posLayout(cfg()));
  });

  it('uses the chosen card size and payment methods in the fixed order', () => {
    const l = posLayout(cfg({ card_size: 'large', payment_methods: ['transfer', 'cash'] }));
    expect(l.cardSize).toBe('large');
    expect(l.paymentMethods).toEqual(['cash', 'transfer']);
  });

  it('«آجل» only when chosen (M9.5c): the default never offers credit', () => {
    expect(posLayout(cfg()).paymentMethods).not.toContain('credit');
    expect(posLayout(cfg({ payment_methods: ['credit', 'cash'] })).paymentMethods).toEqual(['cash', 'credit']);
  });

  it('orders categories by the saved order; unknown ids are ignored and new categories go last', () => {
    expect(orderCategories(cats, ['c', 'x', 'a']).map((c) => c.id)).toEqual(['c', 'a', 'b']);
    expect(orderCategories(cats, []).map((c) => c.id)).toEqual(['a', 'b', 'c']);
  });
});
