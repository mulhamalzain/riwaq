import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { DesignPage } from './DesignPage';

describe('DesignPage', () => {
  it('shows every component section in Arabic', () => {
    render(<DesignPage />);
    expect(screen.getByRole('heading', { level: 1, name: 'معرض المكونات' })).toBeInTheDocument();
    for (const name of ['الألوان', 'الأزرار', 'الحقول', 'المبالغ', 'الحالات', 'النوافذ']) {
      expect(screen.getByRole('heading', { level: 2, name })).toBeInTheDocument();
    }
  });

  it('switches theme and marks the active choice', async () => {
    render(<DesignPage />);
    await userEvent.click(screen.getByRole('radio', { name: 'داكن' }));
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark');
    expect(screen.getByRole('radio', { name: 'داكن' })).toHaveAttribute('aria-checked', 'true');
    await userEvent.click(screen.getByRole('radio', { name: 'تلقائي' }));
    expect(document.documentElement).not.toHaveAttribute('data-theme');
  });
});
