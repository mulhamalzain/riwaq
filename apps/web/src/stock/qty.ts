import { formatKilos, parseKilos } from '../pos/weigh';

const ARABIC_DIGITS = /[٠-٩]/g;
const MAX_PIECES = 100_000;

export type Action = 'receive' | 'increase' | 'decrease' | 'waste';
export type MoveBody = { product_id: string; kind: 'receive' | 'adjust' | 'waste'; qty_milli: number; reason?: string };

/** Pieces as a whole number, or kilos for goods sold by weight -> thousandths; null if invalid. */
export function parseQty(text: string, byWeight: boolean): number | null {
  if (byWeight) return parseKilos(text);
  const plain = text.trim().replace(ARABIC_DIGITS, (d) => String(d.charCodeAt(0) - 0x660));
  if (!/^\d+$/.test(plain)) return null;
  const n = Number(plain);
  return n > 0 && n <= MAX_PIECES ? n * 1000 : null;
}

export function formatQty(milli: number, byWeight: boolean): string {
  const sign = milli < 0 ? '-' : '';
  const abs = Math.abs(milli);
  return sign + (byWeight ? formatKilos(abs) : String(Math.trunc(abs / 1000)));
}

export function moveBody(productId: string, action: Action, qty: number, reason: string): MoveBody {
  if (action === 'receive') return { product_id: productId, kind: 'receive', qty_milli: qty };
  if (action === 'waste') return { product_id: productId, kind: 'waste', qty_milli: qty, reason: reason.trim() };
  return { product_id: productId, kind: 'adjust', qty_milli: action === 'decrease' ? -qty : qty, reason: reason.trim() };
}
