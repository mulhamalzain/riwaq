/**
 * Offline cashier storage (PRD 15.1): cached catalog and shift, and an outbox of sales.
 * Each sale keeps its idempotency key, so a retry after reconnecting can never create a
 * second sale. Sales the server rejects as invalid move to "needs review", never dropped.
 */
import Dexie, { type Table } from 'dexie';
import { ApiError, api, withTimeout } from '../lib/api';

export interface QueuedSale {
  key: string; // idempotency key (primary key)
  tenantId: string;
  createdAt: string; // ISO time on the device
  body: Record<string, unknown>;
  status: 'pending' | 'review';
  error?: string;
}

interface CacheRow {
  key: string;
  value: unknown;
  savedAt: string;
}

class OfflineDb extends Dexie {
  outbox!: Table<QueuedSale, string>;
  cache!: Table<CacheRow, string>;

  constructor() {
    super('riwaq-pos');
    this.version(1).stores({ outbox: 'key, tenantId, status, createdAt', cache: 'key' });
    // Multi-field where() needs a compound index (Dexie docs); WebKit failed without it.
    this.version(2).stores({ outbox: 'key, tenantId, status, createdAt, [tenantId+status]', cache: 'key' });
  }
}

export const db = new OfflineDb();

export async function remember(key: string, value: unknown): Promise<void> {
  await db.cache.put({ key, value, savedAt: new Date().toISOString() });
}

export async function recall<T>(key: string): Promise<T | undefined> {
  return (await db.cache.get(key))?.value as T | undefined;
}

/**
 * Owner rule 2026-12-14: gift cards and discount codes are checked by the server at the moment
 * of the sale, so a sale using one is never kept for later (it could be refused after the
 * customer paid).
 */
export function needsConnection(body: Record<string, unknown>): boolean {
  const payments = Array.isArray(body.payments) ? (body.payments as { method?: unknown }[]) : [];
  return Boolean(body.coupon_code) || payments.some((p) => p.method === 'gift_card');
}

export class NeedsConnectionError extends Error {}

export async function enqueueSale(tenantId: string, body: Record<string, unknown>): Promise<QueuedSale> {
  if (needsConnection(body)) throw new NeedsConnectionError('needs connection');
  const sale: QueuedSale = {
    key: String(body.idempotency_key),
    tenantId,
    createdAt: new Date().toISOString(),
    body: { ...body, occurred_at: new Date().toISOString() },
    status: 'pending',
  };
  await db.outbox.put(sale);
  return sale;
}

export async function pendingCount(tenantId: string): Promise<number> {
  return db.outbox.where('[tenantId+status]').equals([tenantId, 'pending']).count();
}

/** Put the refused sales of this shop back in the queue (same keys, so none can be doubled). */
export async function sendAgain(tenantId: string): Promise<void> {
  await db.outbox.where('[tenantId+status]').equals([tenantId, 'review']).modify({ status: 'pending', error: undefined });
}

/** A sale that gets no answer in this time is tried again later (its key makes that safe). */
export const SYNC_TIMEOUT_MS = 20_000;

let flushing: Promise<{ sent: number; review: number }> | null = null;

/** Send queued sales oldest first. Stops at the first network failure (still offline). */
export function flushOutbox(tenantId: string): Promise<{ sent: number; review: number }> {
  flushing ??= (async () => {
    let sent = 0;
    let review = 0;
    try {
      const queue = await db.outbox.where('[tenantId+status]').equals([tenantId, 'pending']).sortBy('createdAt');
      for (const sale of queue) {
        try {
          await withTimeout(SYNC_TIMEOUT_MS, (signal) => api('/sales', { method: 'POST', body: sale.body, signal }));
          await db.outbox.delete(sale.key);
          sent++;
        } catch (err) {
          if (err instanceof ApiError && err.code === 'NETWORK') break;
          if (err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 401) {
            await db.outbox.update(sale.key, { status: 'review', error: err.message });
            review++;
            continue;
          }
          break; // server error or session issue: keep it pending and retry later
        }
      }
      return { sent, review };
    } finally {
      flushing = null;
    }
  })();
  return flushing;
}

export function isNetworkError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'NETWORK';
}

/** Online: fetch and remember. Offline: the last copy saved on this device (PRD 15.1). */
export async function cached<T>(key: string, load: () => Promise<T>): Promise<T> {
  try {
    const value = await load();
    await remember(key, value);
    return value;
  } catch (err) {
    const saved = isNetworkError(err) ? await recall<T>(key) : undefined;
    if (saved !== undefined) return saved;
    throw err;
  }
}
