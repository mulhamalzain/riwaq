import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import './i18n';
import { App } from './App';

describe('App shell', () => {
  it('renders the Arabic brand and tagline', () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(screen.getByRole('heading', { level: 1, name: 'رِواق' })).toBeInTheDocument();
    expect(screen.getByText('كل محلك… في شاشة واحدة')).toBeInTheDocument();
  });

  it('links to sign-in and to free start', () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(screen.getByRole('link', { name: 'ابدأ مجانًا' })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('link', { name: 'تسجيل الدخول' })).toHaveAttribute('href', '/login');
  });

  it('sets the document to Arabic RTL', () => {
    render(<MemoryRouter><App /></MemoryRouter>);
    expect(document.documentElement.lang).toBe('ar');
    expect(document.documentElement.dir).toBe('rtl');
  });
});
