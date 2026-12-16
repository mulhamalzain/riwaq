import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { PublicMenuPage } from './PublicMenuPage';

// M13.2 (PRD 13.7): public menu /s/:slug renders shop identity, open/closed status,
// ordered sections, Arabic-normalized search, Eastern Arabic digits option, and cart with notes.
describe('public menu page /s/:slug (M13.2)', () => {
  const payload = {
    shop: {
      slug: 'noor-cafe',
      name: 'مقهى النور',
      business_type: 'cafe',
      business_type_name: 'مقهى',
      brand_color: '#0F5A50',
      has_logo: false,
      logo_url: null,
      prices_include_vat: true,
      eastern_digits: true,
      welcome_note: 'أهلًا بكم في مقهى النور',
      opens: '08:00',
      closes: '23:00',
      cutoff_minutes: 15,
      open_now: true,
      accepting_orders: true,
      item_singular: 'منتج',
      item_plural: 'منتجات',
    },
    categories: [
      { id: 'c1', name: 'القهوة' },
      { id: 'c2', name: 'الحلا' },
    ],
    products: [
      {
        id: 'p1',
        category_id: 'c1',
        name: 'سبانيش لاتيه',
        kind: 'item',
        price: 2200,
        tax_bp: 1500,
        image_url: null,
        details: [{ key: 'cal', label: 'السعرات', value: '180 سعرة' }],
      },
      {
        id: 'p2',
        category_id: 'c2',
        name: 'كيكة العسل',
        kind: 'item',
        price: 2500,
        tax_bp: 1500,
        image_url: null,
        details: [],
      },
    ],
    promotions: [],
    table: { id: 't1', name: 'طاولة 3' },
  };

  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(
      new Response(JSON.stringify(payload), { status: 200, headers: { 'content-type': 'application/json' } }),
    )));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('renders branding, table badge, Eastern digits, Arabic search, and cart with notes', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/s/noor-cafe?table=t1']}>
          <Routes>
            <Route path="/s/:slug" element={<PublicMenuPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await screen.findByRole('heading', { level: 1, name: 'مقهى النور' });
    expect(screen.getByText('أهلًا بكم في مقهى النور')).toBeTruthy();
    expect(screen.getByText('طاولة 3')).toBeTruthy();
    expect(screen.getByText('مفتوح الآن')).toBeTruthy();
    // Eastern Arabic numerals for 22.00
    expect(screen.getByText(/٢٢\.٠٠/)).toBeTruthy();

    // Arabic search normalization: «لاتيه» finds «سبانيش لاتيه» and hides «كيكة العسل»
    fireEvent.change(screen.getByLabelText('بحث في المنيو'), { target: { value: 'لاتيه' } });
    expect(screen.getByText('سبانيش لاتيه')).toBeTruthy();
    expect(screen.queryByText('كيكة العسل')).toBeNull();

    // Add item with a note via product detail dialog
    fireEvent.click(screen.getByRole('button', { name: 'إضافة سبانيش لاتيه' }));
    const detail = await screen.findByRole('dialog', { name: 'سبانيش لاتيه' });
    fireEvent.change(within(detail).getByLabelText('ملاحظات على الصنف'), { target: { value: 'بدون سكر' } });
    fireEvent.click(within(detail).getByRole('button', { name: 'أضف إلى السلة' }));

    // Open cart and verify item + note + total
    fireEvent.click(await screen.findByRole('button', { name: /عرض السلة/ }));
    const cart = await screen.findByRole('dialog', { name: 'سلة الطلب' });
    expect(within(cart).getByText('سبانيش لاتيه')).toBeTruthy();
    expect(within(cart).getByText('بدون سكر')).toBeTruthy();
  });
});
