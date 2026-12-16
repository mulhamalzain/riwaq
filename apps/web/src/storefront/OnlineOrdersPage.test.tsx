import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { OnlineOrdersPage } from './OnlineOrdersPage';

// M13.3 (PRD 13.3, 18.2 path 18): merchant «الطلبات» screen lists incoming online orders
// and lets staff accept (with prep time), advance status to ready, or reject with a reason.
describe('merchant online orders page (M13.3)', () => {
  const calls: string[] = [];
  const sampleOrder = {
    id: 'ord-1',
    order_number: 1,
    status: 'new',
    fulfillment: 'pickup',
    table_name: null,
    prep_minutes: null,
    reject_reason: '',
    note: 'بدون سكر',
    net: 2400,
    vat: 0,
    gross: 2400,
    customer_name: 'سعد',
    customer_phone: '0551234567',
    items: [{ product_id: 'p1', name: 'أمريكانو', qty: 2, unit_price: 1200, net: 2400, vat: 0, gross: 2400, note: '' }],
    created_at: '2026-12-16T15:00:00Z',
  };

  beforeEach(() => {
    calls.length = 0;
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`);
      if (String(url).endsWith('/accept')) {
        return Promise.resolve(new Response(JSON.stringify({ ...sampleOrder, status: 'accepted', prep_minutes: 15 }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        }));
      }
      return Promise.resolve(new Response(JSON.stringify({ items: [sampleOrder] }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }));
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('lists incoming orders and accepts an order', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <OnlineOrdersPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByText('طلب رقم 1');
    expect(screen.getByText('سعد')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'قبول الطلب' }));
    await waitFor(() => expect(calls.some((c) => c.includes('/accept'))).toBe(true));
  });
});
