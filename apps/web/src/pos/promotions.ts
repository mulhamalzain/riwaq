import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import { useSession } from '../lib/session';
import { cached } from '../offline/outbox';
import { computeLine, roundHalfUp, type Line } from './money';

/**
 * M12.a: an automatic promotion as the till gets it (GET /promotions/live). The rules here are
 * the server's (services/api/app/pos/promotions.py): the till picks the promotion and names it
 * on the sale item; the server checks it and charges the same amount.
 */
export interface LivePromotion {
  id: string;
  name: string;
  kind: 'percent' | 'amount';
  value: number;
  product_id: string | null;
  category_id: string | null;
  starts_on: string | null;
  ends_on: string | null;
  start_time: string | null;
  end_time: string | null;
}

export function useLivePromotions(enabled = true) {
  const tenant = useSession((s) => s.me?.tenant.id ?? '');
  return useQuery({
    queryKey: ['promotions', 'live'],
    // Kept on the device like the catalog: an offline till still applies them (the server
    // judges an offline sale at the time it happened).
    queryFn: () => cached(`promotions:${tenant}`, () => api<{ items: LivePromotion[] }>('/promotions/live')),
    enabled,
    // A promotion made or stopped by the owner reaches the till within a minute.
    refetchInterval: 60_000,
  });
}

const RIYADH = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Riyadh', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});

/** «2026-12-15» and «16:00» in Riyadh time. */
function riyadh(now: Date): { day: string; time: string } {
  const parts = Object.fromEntries(RIYADH.formatToParts(now).map((p) => [p.type, p.value]));
  return { day: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

export function promotionRunning(p: LivePromotion, now: Date): boolean {
  const { day, time } = riyadh(now);
  if ((p.starts_on && day < p.starts_on) || (p.ends_on && day > p.ends_on)) return false;
  if (!p.start_time || !p.end_time) return true;
  if (p.start_time < p.end_time) return p.start_time <= time && time < p.end_time;
  return time >= p.start_time || time < p.end_time; // crosses midnight
}

function fits(p: LivePromotion, product: { id: string; category_id: string | null }): boolean {
  if (p.product_id) return p.product_id === product.id;
  if (p.category_id) return p.category_id === product.category_id;
  return true;
}

/** The extra line discount (in the price's terms) on what is left of the line. */
export function promotionOff(line: Line, p: LivePromotion): number {
  const left = roundHalfUp(line.unitPrice * line.qtyMilli, 1000) - (line.discount ?? 0);
  if (p.kind === 'percent') return roundHalfUp(left * p.value, 100);
  return Math.min(roundHalfUp(p.value * line.qtyMilli, 1000), left);
}

/** The running promotion that fits this product and takes the most, or null. */
export function bestPromotion(
  product: { id: string; category_id: string | null },
  line: Line,
  promotions: LivePromotion[],
  now: Date,
): { promotion: LivePromotion; off: number } | null {
  let best: { promotion: LivePromotion; off: number } | null = null;
  for (const promotion of promotions) {
    if (!fits(promotion, product) || !promotionRunning(promotion, now)) continue;
    const off = promotionOff(line, promotion);
    if (off > 0 && (best === null || off > best.off)) best = { promotion, off };
  }
  return best;
}

export interface PricedLine {
  line: Line;
  promotion: LivePromotion | null;
  /** What the promotion takes off this line, with VAT (what the customer sees). */
  saved: number;
}

/**
 * The cart with its promotions, after any free stamp-card unit (`freed`: the line discount the
 * reward already took, by product id), in the server's order: reward, promotion, then a code.
 */
export function pricedCart(
  lines: { product: { id: string; category_id: string | null; price: number; tax_bp: number }; qtyMilli: number }[],
  promotions: LivePromotion[],
  now: Date,
  inclusive: boolean,
  freed: (productId: string) => number = () => 0,
): PricedLine[] {
  return lines.map(({ product, qtyMilli }) => {
    const line: Line = { unitPrice: product.price, qtyMilli, taxBp: product.tax_bp, discount: freed(product.id) };
    const best = bestPromotion(product, line, promotions, now);
    if (!best) return { line, promotion: null, saved: 0 };
    const promoted = { ...line, discount: (line.discount ?? 0) + best.off };
    const saved = computeLine(line, inclusive).gross - computeLine(promoted, inclusive).gross;
    return { line: promoted, promotion: best.promotion, saved };
  });
}

/**
 * M12.12 (owner 2026-12-16): an offline sale that uses a promotion with daily hours needs a
 * manager (the server refuses it from anyone without «pos.offline_promotions»).
 */
export function offlineNeedsManager(priced: PricedLine[], permissions: string[]): boolean {
  if (permissions.includes('pos.offline_promotions')) return false;
  return priced.some((p) => p.promotion !== null && p.promotion.start_time !== null);
}
