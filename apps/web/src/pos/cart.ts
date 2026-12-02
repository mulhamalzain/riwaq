import { create } from 'zustand';
import type { Product } from './api';

export interface CartLine {
  product: Product;
  qtyMilli: number;
}

interface CartState {
  lines: CartLine[];
  /** One key per cart: a retried payment never creates a second sale (PRD 7.5). */
  idempotencyKey: string;
  add: (product: Product) => void;
  change: (productId: string, deltaMilli: number) => void;
  remove: (productId: string) => void;
  reset: () => void;
  /** M9.2: the board item (e.g. a car) this sale pays for. */
  payFor: PayFor | null;
  setPayFor: (payFor: PayFor | null) => void;
}

export interface PayFor {
  id: string;
  title: string;
  /** M9.3: «العربون» or «المتبقي» of an order; the server computes the amount. */
  part?: 'all' | 'deposit' | 'remaining';
  /** Shown to the cashier for a part; the server refuses any other amount. */
  amount?: number;
}

const newKey = () => crypto.randomUUID().replace(/-/g, '');

export const useCart = create<CartState>((set) => ({
  lines: [],
  idempotencyKey: newKey(),
  add: (product) =>
    set((s) => {
      const found = s.lines.find((l) => l.product.id === product.id);
      if (found) {
        return { lines: s.lines.map((l) => (l.product.id === product.id ? { ...l, qtyMilli: l.qtyMilli + 1000 } : l)) };
      }
      return { lines: [...s.lines, { product, qtyMilli: 1000 }] };
    }),
  change: (productId, deltaMilli) =>
    set((s) => ({
      lines: s.lines
        .map((l) => (l.product.id === productId ? { ...l, qtyMilli: l.qtyMilli + deltaMilli } : l))
        .filter((l) => l.qtyMilli > 0),
    })),
  remove: (productId) => set((s) => ({ lines: s.lines.filter((l) => l.product.id !== productId) })),
  reset: () => set({ lines: [], idempotencyKey: newKey(), payFor: null }),
  payFor: null,
  setPayFor: (payFor) => set({ payFor }),
}));
