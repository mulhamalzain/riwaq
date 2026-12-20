import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AdminAnnouncementsPage } from './AdminAnnouncementsPage';
import { AdminTemplatesPage } from './AdminTemplatesPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M16.6 AdminAnnouncementsPage & AdminTemplatesPage', () => {
  it('renders announcements list and form', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          items: [
            { id: 'a-1', title: 'إعلان صيانة', body: 'تحديث ليلي', kind: 'info', target_plan: 'all', active: true },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AdminAnnouncementsPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /الإعلانات داخل المنتج/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('إعلان صيانة')).toBeInTheDocument();
    });
  });

  it('renders templates editor list', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => ({
          items: [{ key: 'cafe', name: 'مقهى', description: 'قالب المقهى', kind: 'product' }],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <AdminTemplatesPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /تحرير القوالب/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByDisplayValue('مقهى')).toBeInTheDocument();
    });
  });
});
