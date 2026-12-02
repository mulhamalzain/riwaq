import type { TenantConfig } from '@riwaq/config-schema';

/** Cashier layout chosen in the designer (M7.7a, PRD 9.4), with defaults for older configs. */
export type CardSize = 'small' | 'medium' | 'large';
export type PayMethod = 'cash' | 'card' | 'transfer' | 'credit';
/** Every method the owner can choose in the designer, in the order the cashier shows them. */
export const PAY_METHODS: readonly PayMethod[] = ['cash', 'card', 'transfer', 'credit'];
/** M9.5c: «آجل» is never on by default; the owner (or the grocery template) turns it on. */
const DEFAULT_METHODS: readonly PayMethod[] = ['cash', 'card', 'transfer'];

export interface PosLayout {
  cardSize: CardSize;
  paymentMethods: PayMethod[];
  categoryOrder: string[];
}

export function posLayout(cfg: TenantConfig | undefined): PosLayout {
  const pos = cfg?.pos;
  const chosen = pos?.payment_methods;
  return {
    cardSize: pos?.card_size ?? 'medium',
    paymentMethods: chosen?.length ? PAY_METHODS.filter((m) => chosen.includes(m)) : [...DEFAULT_METHODS],
    categoryOrder: pos?.category_order ?? [],
  };
}

/** Saved order first; ids no longer in the catalog are ignored; new categories keep their place at the end. */
export function orderCategories<T extends { id: string }>(categories: T[], order: string[]): T[] {
  const rank = new Map(order.map((id, i) => [id, i]));
  return categories
    .map((c, i) => ({ c, r: rank.get(c.id) ?? order.length + i }))
    .sort((a, b) => a.r - b.r)
    .map((x) => x.c);
}

/** Receipt layout (M7.7b). Legal fields (VAT number, invoice number, totals, e-invoice QR) are not options. */
export interface ReceiptLayout {
  showBranch: boolean;
  showCrNumber: boolean;
  showPayments: boolean;
  footer: string;
}

export function receiptLayout(cfg: TenantConfig | undefined): ReceiptLayout {
  const r = cfg?.receipt;
  return {
    showBranch: r?.show_branch ?? true,
    showCrNumber: r?.show_cr_number ?? true,
    showPayments: r?.show_payments ?? true,
    footer: r?.footer ?? '',
  };
}
