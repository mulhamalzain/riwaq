import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import '../i18n';
import { ExpensesPage } from './ExpensesPage';

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
}));

vi.mock('../lib/api', () => ({
  api: mocks.api,
  apiBlob: vi.fn(),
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
        permissions: ['expenses.view', 'expenses.manage'],
      },
    };
    return selector ? selector(state) : state;
  },
}));

describe('ExpensesPage (M14.1)', () => {
  it('shows verbatim empty state and creates a recurring expense', async () => {
    mocks.api.mockImplementation(async (path: string, opts?: { method?: string }) => {
      if (path.startsWith('/branches')) return { items: [] };
      if (path.startsWith('/expenses') && (!opts?.method || opts.method === 'GET')) {
        return { items: [], total_halalas: 0, total_vat_halalas: 0 };
      }
      if (path === '/expenses' && opts?.method === 'POST') {
        return {
          id: 'e1',
          branch_id: null,
          category: 'rent',
          title: 'إيجار شهر يناير',
          amount_halalas: 50000,
          vat_halalas: 0,
          expense_date: '2026-12-18',
          recurring_monthly: true,
          attachment_media_id: null,
          notes: '',
        };
      }
      return {};
    });

    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <ExpensesPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('لا توجد مصروفات في هذه الفترة.')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getAllByRole('button', { name: 'إضافة مصروف' })[0]!);
    await user.type(await screen.findByLabelText(/الوصف/), 'إيجار شهر يناير');
    await user.type(screen.getByLabelText(/المبلغ/), '500');
    await user.click(screen.getByLabelText('مصروف شهري متكرر'));
    await user.click(screen.getByRole('button', { name: 'حفظ' }));

    await waitFor(() => {
      expect(mocks.api).toHaveBeenCalledWith(
        '/expenses',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
