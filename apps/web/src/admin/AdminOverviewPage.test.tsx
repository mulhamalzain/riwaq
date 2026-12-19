import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AdminOverviewPage } from './AdminOverviewPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M16.3 AdminOverviewPage', () => {
  it('renders live system health, ZATCA summary, and AI usage per tenant', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          health: {
            database: 'operational',
            redis: 'operational',
            storage: 'operational',
            zatca: { total_invoices: 12, pending_count: 1 },
          },
          ai_usage: [
            {
              tenant_id: 't-1',
              tenant_name: 'مخبز الواحة',
              plan_key: 'start',
              daily_calls: 4,
              monthly_calls: 35,
              daily_quota: 60,
              estimated_cost_halalas: 175,
            },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AdminOverviewPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /نظرة عامة على المنصة/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('مخبز الواحة')).toBeInTheDocument();
    });
    expect(screen.getByText(/12/)).toBeInTheDocument();
  });
});
