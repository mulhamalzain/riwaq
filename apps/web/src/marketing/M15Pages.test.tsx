import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { IndustryPage } from './IndustryPage';
import { PricingPage } from './PricingPage';

describe('M15.2 IndustryPage & PricingPage', () => {
  it('renders dynamic template profile for /for/restaurant and links to /login', () => {
    render(
      <MemoryRouter initialEntries={['/for/restaurant']}>
        <Routes>
          <Route path="/for/:slug" element={<IndustryPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: /مطعم/ })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'ابدأ بهذا النشاط' })).toHaveAttribute('href', '/login');
    expect(screen.getByText(/كباب لحم/)).toBeInTheDocument();
  });

  it('renders plans, VAT-inclusive note, annual discount, and branch calculator on /pricing', async () => {
    render(
      <MemoryRouter initialEntries={['/pricing']}>
        <PricingPage />
      </MemoryRouter>,
    );
    expect(screen.getByText(/تجربة مجانية 14 يومًا/)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'البداية' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'النمو' })).toBeInTheDocument();
    expect(screen.getByText(/شاملة ضريبة القيمة المضافة/)).toBeInTheDocument();
    expect(screen.getByText(/قسّطها/)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /سنوي/ }));
    expect(screen.getByText(/شهران مجانًا/)).toBeInTheDocument();
  });
});
