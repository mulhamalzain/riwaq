import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import './i18n';
import { App } from './App';

describe('Marketing Landing Page (M15.1)', () => {
  it('renders header navigation, hero headline, and honest CTA links', () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(screen.getByRole('heading', { level: 1, name: 'كل محلك… في شاشة واحدة' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'ابدأ مجانًا' })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', { name: 'تسجيل الدخول' })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', { name: 'ابدأ تجربتك المجانية' })).toHaveAttribute('href', '/login');
    expect(screen.getAllByRole('link', { name: 'الأسعار' })[0]).toHaveAttribute('href', '/pricing');
    expect(screen.getByRole('link', { name: 'سياسة الخصوصية' })).toHaveAttribute('href', '/privacy');
    expect(screen.getByRole('link', { name: 'الشروط والأحكام' })).toHaveAttribute('href', '/terms');
    expect(screen.getByText(/جميع الحقوق محفوظة/)).toBeInTheDocument();
  });

  it('sets the document to Arabic RTL and avoids fake proof claims', () => {
    const { container } = render(<MemoryRouter><App /></MemoryRouter>);
    expect(document.documentElement.lang).toBe('ar');
    expect(document.documentElement.dir).toBe('rtl');
    expect(container.textContent).not.toMatch(/6000|معتمد من الهيئة/);
  });
});
