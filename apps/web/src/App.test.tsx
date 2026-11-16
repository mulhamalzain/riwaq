import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import './i18n';
import { App } from './App';

describe('App shell', () => {
  it('renders the Arabic brand and tagline', () => {
    render(<App />);
    expect(screen.getByRole('heading', { level: 1, name: 'رِواق' })).toBeInTheDocument();
    expect(screen.getByText('كل محلك… في شاشة واحدة')).toBeInTheDocument();
  });

  it('sets the document to Arabic RTL', () => {
    render(<App />);
    expect(document.documentElement.lang).toBe('ar');
    expect(document.documentElement.dir).toBe('rtl');
  });
});
