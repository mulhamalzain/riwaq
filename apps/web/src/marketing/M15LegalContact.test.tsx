import '../i18n';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';

import { ContactPage } from './ContactPage';
import { PrivacyPage } from './PrivacyPage';
import { TermsPage } from './TermsPage';

describe('M15.3 legal and contact pages', () => {
  it('renders PDPL privacy policy in Arabic with processors and rights', () => {
    render(
      <MemoryRouter>
        <PrivacyPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: /سياسة الخصوصية/ })).toBeInTheDocument();
    expect(screen.getByText(/داخل المملكة/)).toBeInTheDocument();
    expect(screen.getByText(/المساعد الذكي/)).toBeInTheDocument();
  });

  it('renders Arabic terms page', () => {
    render(
      <MemoryRouter>
        <TermsPage />
      </MemoryRouter>,
    );
    expect(screen.getByRole('heading', { level: 1, name: /الشروط والأحكام/ })).toBeInTheDocument();
  });

  it('renders contact form with required Arabic fields and submit button', () => {
    render(
      <MemoryRouter>
        <ContactPage />
      </MemoryRouter>,
    );
    expect(screen.getByLabelText(/الاسم/)).toBeInTheDocument();
    expect(screen.getByLabelText(/رقم الجوال/)).toBeInTheDocument();
    expect(screen.getByLabelText(/اسم النشاط/)).toBeInTheDocument();
    expect(screen.getByLabelText(/نوع النشاط/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /أرسل/ })).toBeInTheDocument();
  });
});
