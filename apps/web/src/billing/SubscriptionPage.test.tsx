import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SubscriptionPage } from './SubscriptionPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M16.4 SubscriptionPage', () => {
  it('renders current subscription, payment method, and tax invoices', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes('/api/v1/public/plans')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                {
                  key: 'start',
                  name: 'البداية',
                  monthly_halalas: 14900,
                  annual_halalas: 149000,
                  extra_branch_halalas: 4900,
                },
                {
                  key: 'growth',
                  name: 'النمو',
                  monthly_halalas: 29900,
                  annual_halalas: 299000,
                  extra_branch_halalas: 7900,
                },
              ],
            }),
          };
        }
        return {
          ok: true,
          status: 200,
          json: async () => ({
            subscription: {
              plan_key: 'start',
              cycle: 'monthly',
              branches_count: 1,
              status: 'active',
              payment_method_label: 'مدى •••• 4242',
              grace_until: null,
              current_period_end: '2027-01-19T00:00:00+00:00',
            },
            invoices: [
              {
                id: 'inv-1',
                invoice_number: 'RWQ-SUB-00001',
                gross_halalas: 14900,
                vat_halalas: 1943,
                issued_at: '2026-12-20T09:00:00+03:00',
              },
            ],
          }),
        };
      }),
    );

    render(
      <MemoryRouter>
        <SubscriptionPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /الاشتراك والفواتير/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('RWQ-SUB-00001')).toBeInTheDocument();
    });
    expect(screen.getByText(/4242/)).toBeInTheDocument();
  });
});
