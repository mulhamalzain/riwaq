import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { BookPage } from './BookPage';

// M13.5 (PRD 13.7, 13.8): public booking screen uses Arabic DateInput + 12h time selector,
// never browser <input type="date"> or <input type="time">, and returns a booking code.
describe('public booking page /s/:slug/book (M13.5)', () => {
  const posted: unknown[] = [];

  beforeEach(() => {
    posted.length = 0;
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posted.push(JSON.parse(String(init.body)));
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: 'b1',
              code: 'B-1001',
              status: 'confirmed',
              kind: 'table',
              resource_label: 'طاولة 1',
              starts_at: '2026-12-20T18:00:00+03:00',
              duration_minutes: 60,
            }),
            { status: 201, headers: { 'content-type': 'application/json' } },
          ),
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            bookings_enabled: true,
            kind: 'table',
            slot_minutes: 60,
            resources: [{ key: 't1', label: 'طاولة 1', seats: 4 }],
            services: [],
            shop_name: 'مطعم الرواق',
          }),
          { status: 200, headers: { 'content-type': 'application/json' } },
        ),
      );
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('uses Arabic date/time controls and submits a booking', async () => {
    const { container } = render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/s/book-rest/book']}>
          <Routes>
            <Route path="/s/:slug/book" element={<BookPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await screen.findByRole('heading', { level: 1, name: /احجز/ });
    expect(container.querySelector('input[type="date"], input[type="time"]')).toBeNull();

    fireEvent.change(screen.getByLabelText('اليوم'), { target: { value: '20' } });
    fireEvent.change(screen.getByLabelText('الشهر'), { target: { value: '12' } });
    fireEvent.change(screen.getByLabelText('السنة'), { target: { value: '2026' } });
    fireEvent.change(screen.getByLabelText('الاسم'), { target: { value: 'خالد' } });
    fireEvent.change(screen.getAllByLabelText('رقم الجوال')[0]!, { target: { value: '0551112233' } });
    fireEvent.click(screen.getByRole('button', { name: 'تأكيد الحجز' }));

    await waitFor(() => expect(posted).toHaveLength(1));
    await screen.findByText('B-1001');
  });
});
