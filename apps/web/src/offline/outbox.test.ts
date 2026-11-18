import 'fake-indexeddb/auto';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { db, enqueueSale, flushOutbox, pendingCount } from './outbox';

function reply(status: number, body: unknown = {}) {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
}

beforeEach(async () => {
  await db.outbox.clear();
});
afterEach(() => vi.unstubAllGlobals());

describe('offline outbox', () => {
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
});
