import '../i18n';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import { ToolsPage } from './ToolsPage';

describe('M15.4 ToolsPage', () => {
  it('renders all 9 client-side Arabic tools and computes VAT accurately', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ToolsPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { level: 1, name: /أدوات مجانية/ })).toBeInTheDocument();

    // Check all 9 tool tabs exist
    expect(screen.getByRole('tab', { name: /ضريبة القيمة المضافة/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /رمز الاستجابة السريعة للمنيو/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /تكلفة الوجبة/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /رابط واتساب/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /رسوم الدفع الإلكتروني/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /نقطة التعادل/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /فاتورة بسيطة/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /هامش الربح/ })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /مولّد أسماء/ })).toBeInTheDocument();

    // Switch to VAT tab and test 100 -> 115.00
    await user.click(screen.getByRole('tab', { name: /ضريبة القيمة المضافة/ }));
    const amountInput = screen.getByLabelText(/المبلغ/);
    await user.clear(amountInput);
    await user.type(amountInput, '100');
    expect(screen.getByText('115.00')).toBeInTheDocument();

    // Switch to Simple Invoice tab and verify non-tax warning
    await user.click(screen.getByRole('tab', { name: /فاتورة بسيطة/ }));
    expect(screen.getByText(/غير ضريبية/)).toBeInTheDocument();
  });
});
