import '../i18n';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HelpPage } from './HelpPage';
import { StatusPage } from './StatusPage';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('M15.5 HelpPage and StatusPage', () => {
  it('renders Arabic help center and filters articles by search query', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <HelpPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /مركز المساعدة/ })).toBeInTheDocument();
    const search = screen.getByRole('searchbox');
    await user.type(search, 'الفوترة');
    expect(screen.getByRole('heading', { level: 2, name: /الفوترة الإلكترونية/ })).toBeInTheDocument();

    await user.clear(search);
    await user.type(search, 'كلمةغيرموجودة999');
    expect(screen.getByText(/لا توجد مقالات مطابقة/)).toBeInTheDocument();
  });

  it('renders live platform status from /api/v1/public/status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          overall: 'operational',
          checked_at: '2026-12-19T16:00:00+03:00',
          components: [
            { key: 'api', label: 'واجهة النظام', status: 'operational' },
            { key: 'database', label: 'قاعدة البيانات', status: 'operational' },
            { key: 'redis', label: 'الذاكرة المؤقتة', status: 'operational' },
            { key: 'storage', label: 'تخزين الملفات', status: 'operational' },
          ],
        }),
      }),
    );

    render(
      <MemoryRouter>
        <StatusPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /حالة المنصة/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('قاعدة البيانات')).toBeInTheDocument();
    });
    expect(screen.getAllByText(/يعمل بشكل طبيعي/).length).toBeGreaterThanOrEqual(1);
  });
});
