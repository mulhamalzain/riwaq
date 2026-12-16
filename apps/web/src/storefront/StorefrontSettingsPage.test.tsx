import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { StorefrontSettingsPage } from './StorefrontSettingsPage';

// M13.1 (PRD 13.7, 13.18): merchant storefront settings use 12h Arabic clock options (never
// browser <input type="time">), display shop & table QRs, and save slug / hours / eastern digits.
describe('merchant storefront settings screen (M13.1)', () => {
  const saved: unknown[] = [];
  const sample = {
    slug: 's-cafe1234',
    enabled: true,
    opens: '08:00',
    closes: '22:00',
    cutoff_minutes: 15,
    eastern_digits: false,
    welcome_note: '',
    brand_color: '#0F5A50',
    qr_svg: '<svg viewBox="0 0 10 10"></svg>',
    tables: [{ id: 't-1', name: 'طاولة 1', qr_svg: '<svg viewBox="0 0 10 10"></svg>' }],
  };

  beforeEach(() => {
    saved.length = 0;
    vi.stubGlobal('fetch', vi.fn((_url: string, init?: RequestInit) => {
      if (init?.method === 'PUT') {
        const payload = JSON.parse(String(init.body));
        saved.push(payload);
        return Promise.resolve(new Response(JSON.stringify({ ...sample, ...payload }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        }));
      }
      return Promise.resolve(new Response(JSON.stringify(sample), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }));
    }));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('has no browser time input, renders table QRs, and saves settings', async () => {
    const { container } = render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <StorefrontSettingsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await screen.findByDisplayValue('s-cafe1234');
    expect(container.querySelector('input[type="time"], input[type="date"]')).toBeNull();
    expect(screen.getByText('طاولة 1')).toBeTruthy();

    fireEvent.change(screen.getByLabelText('رابط المنيو'), { target: { value: 'riwaq-cafe' } });
    fireEvent.click(screen.getByLabelText('الأرقام المشرقية (٠-٩) في المنيو العام'));
    fireEvent.click(screen.getByRole('button', { name: 'حفظ الإعدادات' }));

    await waitFor(() => expect(saved).toHaveLength(1));
    expect(saved[0]).toMatchObject({ slug: 'riwaq-cafe', eastern_digits: true });
  });
});
