import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import '../i18n';
import { QuotesPage } from './QuotesPage';

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  apiBlob: vi.fn(),
}));

vi.mock('../lib/api', () => ({
  api: mocks.api,
  apiBlob: mocks.apiBlob,
  ApiError: class ApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
}));

vi.mock('../lib/session', () => ({
  useSession: (selector?: (s: { me: { permissions: string[] } }) => unknown) => {
    const state = {
      me: {
        permissions: ['orders.manage', 'pos.sell'],
      },
    };
    return selector ? selector(state) : state;
  },
}));

describe('QuotesPage (M14.5)', () => {
  it('lists quotes and converts an accepted quote to invoice', async () => {
    mocks.api.mockImplementation(async (path: string, opts?: { method?: string }) => {
      if (path === '/catalog') return { products: [{ id: 'p1', name: 'كبسة', price: 5000 }] };
      if (path === '/quotes' && (!opts?.method || opts.method === 'GET')) {
        return {
          items: [
            {
              id: 'q1',
              quote_number: 'Q-0001',
              public_token: 'tok1',
              customer_name: 'شركة النور',
              customer_phone: '0551112233',
              status: 'accepted',
              valid_until: '2027-01-01',
              subtotal_halalas: 10000,
              vat_halalas: 1500,
              gross_halalas: 11500,
              converted_order_id: null,
              notes: '',
            },
          ],
        };
      }
      if (path === '/quotes/q1/convert' && opts?.method === 'POST') {
        return { quote: { id: 'q1', status: 'converted' }, order: { id: 'o1', gross: 11500 } };
      }
      return {};
    });

    render(
      <MemoryRouter>
        <QuotesPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Q-0001')).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: 'تحويل إلى فاتورة' }));
    await waitFor(() => {
      expect(mocks.api).toHaveBeenCalledWith(
        '/quotes/q1/convert',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
