import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AdminTenantsPage } from './AdminTenantsPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M16.1 AdminTenantsPage', () => {
  it('renders tenant list with suspend and reactivate actions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            {
              id: 't-1',
              name: 'مقهى الديوان',
              business_type: 'cafe',
              plan_key: 'start',
              status: 'active',
              suspended_reason: '',
              branches_count: 2,
            },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AdminTenantsPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /إدارة المستأجرين/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('مقهى الديوان')).toBeInTheDocument();
    });
    expect(screen.getByRole('button', { name: /تعليق/ })).toBeInTheDocument();
  });
});
