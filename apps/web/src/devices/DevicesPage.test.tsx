import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useSession } from '../lib/session';
import { DevicesPage } from './DevicesPage';

describe('M17.3 DevicesPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useSession.setState({
      accessToken: 'tok',
      me: {
        user: { id: 'u1', display_name: 'مالك', phone: '0500000001', email: null },
        tenant: { id: 't1', name: 'مقهى', business_type: 'cafe', business_type_name: 'مقهى' },
        role: { key: 'owner', name: 'مالك' },
        permissions: ['settings.edit', 'pos.sell', 'pos.open_drawer'],
        tenants: [],
        profile: {} as never,
      },
    });
  });

  it('renders devices list and setup instructions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            {
              id: 'd1',
              branch_id: null,
              name: 'طابعة الكاشير',
              kind: 'receipt_printer',
              connection_type: 'fake',
              address: 'fake://p1',
              paper_width_mm: 80,
              pairing_code: '123456',
              is_default: true,
              status: 'connected',
            },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <DevicesPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: 'الطابعات والأجهزة' })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('طابعة الكاشير')).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'طباعة تجريبية' })).toBeInTheDocument();
  });

  it('shows no-permission message when settings.edit is missing', () => {
    useSession.setState({
      accessToken: 'tok',
      me: {
        user: { id: 'u2', display_name: 'كاشير', phone: '0500000002', email: null },
        tenant: { id: 't1', name: 'مقهى', business_type: 'cafe', business_type_name: 'مقهى' },
        role: { key: 'cashier', name: 'كاشير' },
        permissions: ['pos.sell'],
        tenants: [],
        profile: {} as never,
      },
    });

    render(
      <MemoryRouter>
        <DevicesPage />
      </MemoryRouter>,
    );

    expect(screen.getByText(/ليس لديك صلاحية/)).toBeInTheDocument();
  });
});
