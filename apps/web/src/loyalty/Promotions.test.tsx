import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { Promotions } from './Promotions';

// M12.10 (owner 2026-12-15): the promotion's days and hours use the Arabic date/time element
// from M11 (DateInput), never the browser's own fields that show «11:59 PM» or «mm/dd/yyyy».
describe('add a promotion: days and hours in Arabic (M12.10)', () => {
  const posted: unknown[] = [];
  beforeEach(() => {
    posted.length = 0;
    vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posted.push(JSON.parse(String(init.body)));
        return Promise.resolve(new Response(JSON.stringify({ name: 'ساعة القهوة' }), { status: 201, headers: { 'content-type': 'application/json' } }));
      }
      const body = String(url).includes('/catalog') ? { categories: [], products: [] } : { items: [] };
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200, headers: { 'content-type': 'application/json' } }));
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('has no browser date or time field and sends 24-hour times', async () => {
    render(<QueryClientProvider client={new QueryClient()}><Promotions /></QueryClientProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'إضافة عرض' }));
    const dialog = await screen.findByRole('dialog', { name: 'إضافة عرض' });
    expect(dialog.querySelector('input[type="time"], input[type="date"]')).toBeNull();

    fireEvent.change(within(dialog).getByLabelText('اسم العرض'), { target: { value: 'ساعة القهوة' } });
    fireEvent.change(within(dialog).getByLabelText('النسبة المئوية'), { target: { value: '20' } });
    const from = within(dialog).getByRole('group', { name: /من الساعة/ });
    fireEvent.change(within(from).getByLabelText('الساعة'), { target: { value: '3' } });
    fireEvent.change(within(from).getByLabelText('الدقيقة'), { target: { value: '00' } });
    fireEvent.change(within(from).getByLabelText('ص أو م'), { target: { value: 'pm' } });
    const to = within(dialog).getByRole('group', { name: /إلى الساعة/ });
    fireEvent.change(within(to).getByLabelText('الساعة'), { target: { value: '5' } });
    fireEvent.change(within(to).getByLabelText('الدقيقة'), { target: { value: '00' } });
    fireEvent.change(within(to).getByLabelText('ص أو م'), { target: { value: 'pm' } });
    expect(within(dialog).getByRole('group', { name: /أول يوم/ })).toBeTruthy();
    expect(within(dialog).getByRole('group', { name: /آخر يوم/ })).toBeTruthy();

    fireEvent.click(within(dialog).getByRole('button', { name: 'إضافة' }));
    await waitFor(() => expect(posted).toHaveLength(1));
    expect(posted[0]).toMatchObject({ start_time: '15:00', end_time: '17:00', starts_on: null, ends_on: null });
  });
});
