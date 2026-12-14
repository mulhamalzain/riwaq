import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { SYNC_TIMEOUT_MS, db, enqueueSale, flushOutbox, needsConnection, pendingCount } from './outbox';

function reply(status: number, body: unknown = {}) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}

beforeEach(async () => {
  await db.outbox.clear();
});
afterEach(() => vi.unstubAllGlobals());

describe('offline outbox', () => {
  // Owner rule 2026-12-14: gift cards and discount codes are never kept for later.
  it('never keeps a sale paid by gift card or with a discount code', async () => {
    const card = { idempotency_key: 'g-1', payments: [{ method: 'gift_card', amount: 500, gift_card_code: '123412341234' }] };
    const code = { idempotency_key: 'c-1', coupon_code: 'TEN', payments: [{ method: 'cash', amount: 500 }] };
    const plain = { idempotency_key: 'p-1', payments: [{ method: 'cash', amount: 500 }] };
    expect(needsConnection(card)).toBe(true);
    expect(needsConnection(code)).toBe(true);
    expect(needsConnection(plain)).toBe(false);
    await expect(enqueueSale('t1', card)).rejects.toThrow();
    await expect(enqueueSale('t1', code)).rejects.toThrow();
    expect(await pendingCount('t1')).toBe(0);
  });

  it('keeps the idempotency key and the device time', async () => {
    const sale = await enqueueSale('t1', { idempotency_key: 'k-1', items: [] });
    expect(sale.key).toBe('k-1');
    expect(sale.body.occurred_at).toEqual(expect.any(String));
    expect(await pendingCount('t1')).toBe(1);
  });

  it('sends oldest first and removes each sent sale once', async () => {
    const order: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (_u: string, init?: RequestInit) => {
      order.push(JSON.parse(String(init?.body)).idempotency_key);
      return reply(201);
    }));
    await enqueueSale('t1', { idempotency_key: 'a' });
    await new Promise((r) => setTimeout(r, 5));
    await enqueueSale('t1', { idempotency_key: 'b' });
    expect(await flushOutbox('t1')).toEqual({ sent: 2, review: 0 });
    expect(order).toEqual(['a', 'b']);
    expect(await pendingCount('t1')).toBe(0);
  });

  it('stops at a network failure and keeps the rest pending', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('offline'); }));
    await enqueueSale('t1', { idempotency_key: 'x' });
    expect(await flushOutbox('t1')).toEqual({ sent: 0, review: 0 });
    expect(await pendingCount('t1')).toBe(1);
  });

  it('moves invalid sales to review instead of dropping them', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply(422, { code: 'PRODUCT_UNAVAILABLE', message: 'هذا المنتج غير متاح للبيع.' })));
    await enqueueSale('t1', { idempotency_key: 'bad' });
    expect(await flushOutbox('t1')).toEqual({ sent: 0, review: 1 });
    const row = await db.outbox.get('bad');
    expect(row?.status).toBe('review');
    expect(row?.error).toBe('هذا المنتج غير متاح للبيع.');
  });

  it('does not mix tenants', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply(201)));
    await enqueueSale('t1', { idempotency_key: 'one' });
    await enqueueSale('t2', { idempotency_key: 'two' });
    expect(await flushOutbox('t1')).toEqual({ sent: 1, review: 0 });
    expect(await pendingCount('t2')).toBe(1);
  });

  it('gives up on a request that never answers, so the next try can send it (M6.7)', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    try {
      // Answers nothing, but obeys the abort signal as a real fetch does.
      vi.stubGlobal('fetch', vi.fn((_u: string, init?: RequestInit) => new Promise((_ok, fail) => {
        init?.signal?.addEventListener('abort', () => fail(new DOMException('aborted', 'AbortError')));
      })));
      await enqueueSale('t1', { idempotency_key: 'hung' });
      const first = flushOutbox('t1');
      await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
      await vi.advanceTimersByTimeAsync(SYNC_TIMEOUT_MS);
      expect(await first).toEqual({ sent: 0, review: 0 });
      expect(await pendingCount('t1')).toBe(1);

      vi.stubGlobal('fetch', vi.fn(async () => reply(201)));
      expect(await flushOutbox('t1')).toEqual({ sent: 1, review: 0 });
    } finally {
      vi.useRealTimers();
    }
  });
});
