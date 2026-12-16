import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { Coupons } from './Coupons';

// M12.13 (HANDOFF 2026-12-16): «آخر يوم» in «رموز الخصم» uses the Arabic DateInput element
// from M11, never the browser's own <input type="date"> that shows «mm/dd/yyyy».
describe('add a discount code: last day in Arabic (M12.13)', () => {
  const posted: unknown[] = [];
  beforeEach(() => {
    posted.length = 0;
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posted.push(JSON.parse(String(init.body)));
        return Promise.resolve(new Response(JSON.stringify({ code: 'TEN' }), { status: 201, headers: { 'content-type': 'application/json' } }));
      }
      return Promise.resolve(new Response(JSON.stringify({ items: [] }), { status: 200, headers: { 'content-type': 'application/json' } }));
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('has no browser date field and sends the picked ISO date', async () => {
    render(<QueryClientProvider client={new QueryClient()}><Coupons /></QueryClientProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'إضافة رمز خصم' }));
    const dialog = await screen.findByRole('dialog', { name: 'إضافة رمز خصم' });
    expect(dialog.querySelector('input[type="date"], input[type="time"]')).toBeNull();

    fireEvent.change(within(dialog).getByLabelText('الرمز'), { target: { value: 'ten' } });
    fireEvent.change(within(dialog).getByLabelText('النسبة المئوية'), { target: { value: '10' } });
    const lastDay = within(dialog).getByRole('group', { name: /آخر يوم/ });
    fireEvent.change(within(lastDay).getByLabelText('اليوم'), { target: { value: '25' } });
    fireEvent.change(within(lastDay).getByLabelText('الشهر'), { target: { value: '12' } });
    fireEvent.change(within(lastDay).getByLabelText('السنة'), { target: { value: '2026' } });

    fireEvent.click(within(dialog).getByRole('button', { name: 'إضافة' }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ code: 'TEN', kind: 'percent', value: 10, expires_on: '2026-12-25' });
  });
});
