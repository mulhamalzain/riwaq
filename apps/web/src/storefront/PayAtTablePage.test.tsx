import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { PayAtTablePage } from './PayAtTablePage';

// M13.4 (PRD 13.7 «الدفع على الطاولة»): guest scans table QR, views open bill,
// picks split mode (all / items / equal) and optional tip, and receives an Arabic receipt.
describe('pay at table page (M13.4)', () => {
  const posted: unknown[] = [];
  const bill = {
    has_open_bill: true,
    table_id: 't1',
    table_name: 'طاولة 1',
    ticket_number: 7,
    items: [
      { id: 'i1', name: 'برجر لحم', qty_milli: 1000, unit_price: 4000, gross: 4000, paid: false },
      { id: 'i2', name: 'عصير', qty_milli: 1000, unit_price: 2000, gross: 2000, paid: true },
    ],
    total: 6000,
    paid_amount: 2000,
    due: 4000,
    eastern_digits: false,
    brand_color: '#0F5A50',
  };

  beforeEach(() => {
    posted.length = 0;
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posted.push(JSON.parse(String(init.body)));
        return Promise.resolve(
          new Response(
            JSON.stringify({
              receipt_number: 'T-1001',
              table_name: 'طاولة 1',
              amount_halalas: 4000,
              tip_halalas: 400,
              total_paid_halalas: 4400,
              remaining_due: 0,
              ticket_closed: true,
              created_at: '2026-12-18T12:00:00Z',
            }),
            { status: 201, headers: { 'content-type': 'application/json' } },
          ),
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify(bill), { status: 200, headers: { 'content-type': 'application/json' } }),
      );
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('shows open bill, applies 10% tip, pays, and displays Arabic receipt', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/s/table-rest/table/t1/pay']}>
          <Routes>
            <Route path="/s/:slug/table/:tableId/pay" element={<PayAtTablePage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await screen.findByRole('heading', { level: 1, name: /طاولة 1/ });
    expect(screen.getByText(/برجر لحم/)).toBeTruthy();
    expect(screen.getByText('مدفوع')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: '10%' }));
    fireEvent.click(screen.getByRole('button', { name: 'ادفع الآن' }));

    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ mode: 'all', tip_halalas: 400 });
    await screen.findByText('T-1001');
  });
});
