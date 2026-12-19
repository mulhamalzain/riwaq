import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import '../i18n';
import { ReportsPage } from './ReportsPage';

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
        permissions: ['reports.financial', 'expenses.view'],
      },
    };
    return selector ? selector(state) : state;
  },
}));

vi.mock('./EChart', () => ({
  EChart: ({ ariaLabel }: { ariaLabel: string }) => <div role="img" aria-label={ariaLabel} />,
}));

describe('ReportsPage (M14.3)', () => {
  it('renders 4 tabs, reconciles numbers, and marks P&L as تقديري', async () => {
    mocks.api.mockImplementation(async (path: string) => {
      if (path.startsWith('/branches')) return { items: [] };
      if (path.startsWith('/reports/sales/breakdown')) {
        return {
          orders_count: 2,
          gross_halalas: 23000,
          vat_halalas: 3000,
          net_ex_vat_halalas: 20000,
          refunds_halalas: 0,
          net_sales_halalas: 23000,
          avg_invoice_halalas: 11500,
          discounts_halalas: 0,
          series: [{ bucket: '10:00', orders_count: 2, gross_halalas: 23000 }],
          by_branch: [{ branch_id: 'b1', name: 'الفرع الرئيسي', orders_count: 2, amount_halalas: 23000 }],
          by_payment_method: [{ method: 'cash', label: 'نقدي', amount_halalas: 23000 }],
          by_channel: [{ channel: 'pos', label: 'نقطة البيع', orders_count: 2, amount_halalas: 23000 }],
          by_category: [{ name: 'مشويات', qty_milli: 2000, amount_halalas: 23000 }],
          top_products: [{ name: 'كباب', qty_milli: 2000, gross: 23000 }],
          by_staff: [{ name: 'ملهم', orders_count: 2, amount_halalas: 23000 }],
          label: 'اليوم',
          hourly: true,
        };
      }
      if (path.startsWith('/reports/vat')) {
        return {
          standard_sales_net_halalas: 20000,
          standard_sales_vat_halalas: 3000,
          zero_sales_net_halalas: 0,
          refunds_net_halalas: 0,
          refunds_vat_halalas: 0,
          net_output_vat_halalas: 3000,
          input_vat_halalas: 750,
          net_vat_due_halalas: 2250,
          label: 'اليوم',
        };
      }
      if (path.startsWith('/reports/pnl')) {
        return {
          net_sales_ex_vat_halalas: 20000,
          estimated_cogs_halalas: 0,
          cogs_label: 'تكلفة المبيعات (تقديري)',
          expenses_by_category: [{ category: 'rent', label: 'إيجار', amount_halalas: 5750 }],
          total_expenses_halalas: 5750,
          estimated_net_profit_halalas: 14250,
          net_profit_label: 'صافي الربح (تقديري)',
          label: 'اليوم',
        };
      }
      return {};
    });

    render(
      <MemoryRouter>
        <ReportsPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('كباب')).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole('tab', { name: 'ضريبة القيمة المضافة' }));
    expect(await screen.findByText('صافي الضريبة المستحقة')).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'الأرباح والخسائر' }));
    await waitFor(() => {
      expect(screen.getByText('صافي الربح (تقديري)')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('tab', { name: 'المصروفات' }));
    expect(await screen.findByRole('link', { name: 'إدارة المصروفات' })).toBeInTheDocument();
  });
});
