import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AdminPlansPage } from './AdminPlansPage';
import { AdminSupportPage } from './AdminSupportPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M16.2 AdminPlansPage & AdminSupportPage', () => {
  it('renders editable plans from API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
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
              ai_edits_per_day: 30,
              ai_questions_per_day: 30,
              max_products: 1000,
              active: true,
            },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AdminPlansPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /إدارة الباقات والأسعار/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('البداية')).toBeInTheDocument();
    });
  });

  it('renders leads, support tickets, and feature requests', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes('/leads')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                { id: 'l-1', name: 'أحمد', phone: '0501234567', business_name: 'مقهى', business_type: 'cafe', status: 'new', notes: '' },
              ],
            }),
          };
        }
        if (url.includes('/tickets')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [
                { id: 't-1', tenant_id: 'ten-1', tenant_name: 'مقهى', subject: 'مشكلة طابعة', details: 'تفصيل', status: 'open', admin_reply: '' },
              ],
            }),
          };
        }
        if (url.includes('/feature-requests')) {
          return {
            ok: true,
            status: 200,
            json: async () => ({
              items: [{ id: 'f-1', tenant_id: 'ten-1', tenant_name: 'مقهى', title: 'ميزة جديدة', source: 'merchant', status: 'new' }],
            }),
          };
        }
        return { ok: true, status: 200, json: async () => ({ is_platform_admin: true, totp_enabled: true, two_fa_verified: true }) };
      }),
    );

    render(
      <MemoryRouter>
        <AdminSupportPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /العملاء المحتملون والدعم/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('مشكلة طابعة')).toBeInTheDocument();
    });
    expect(screen.getByText('ميزة جديدة')).toBeInTheDocument();
  });
});
