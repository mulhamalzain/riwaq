import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import '../i18n';
import type { Invoice } from './api';
import { receiptLayout } from './layout';
import { InvoiceView, refundMethods } from './Receipt';

const invoice = {
  id: 'i1', kind: 'simplified', number: 'INV-1', issued_at: '2026-11-21T10:00:00Z',
  seller: { name: 'مقهى الإيصال', branch: 'الفرع الرئيسي', vat_number: '300000000000003', cr_number: '1010101010', address: null },
  lines: [], net: 1391, vat: 209, gross: 1600, original_invoice_id: null, reason: null, zatca: null,
} as unknown as Invoice;
const payments = [{ method: 'cash', amount: 1600, tendered: 2000, change: 400 }] as never;

describe('receipt layout (M7.7b)', () => {
  it('defaults show everything and no footer', () => {
    expect(receiptLayout(undefined)).toEqual({ showBranch: true, showCrNumber: true, showPayments: true, footer: '' });
  });

  it('hides optional fields, shows the footer, and always keeps the legal ones', () => {
    const layout = receiptLayout({ receipt: { show_branch: false, show_cr_number: false, show_payments: false, footer: 'شكرًا لزيارتكم' } } as never);
    render(<InvoiceView invoice={invoice} payments={payments} layout={layout} reviewQrSvg="<svg></svg>" />);
    expect(screen.queryByText('الفرع الرئيسي')).not.toBeInTheDocument();
    expect(screen.queryByText('1010101010')).not.toBeInTheDocument();
    expect(screen.queryByText('نقدًا')).not.toBeInTheDocument();
    expect(screen.getByText('شكرًا لزيارتكم')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'رمز التقييم' })).toBeInTheDocument();
    expect(screen.getByText('300000000000003')).toBeInTheDocument(); // VAT number: always
    expect(screen.getByText('INV-1')).toBeInTheDocument(); // invoice number: always
  });
});

// M12.5: the refund screen offers «نقاط» when the sale had a customer, and «بطاقة هدية» when a
// gift card paid it (the server sends the amount back to that card).
describe('refund methods (M12.5)', () => {
  const base = { id: 's1', items: [], invoice, customer_id: null, payments: [{ method: 'cash', amount: 1600, tendered: null, change: null }] };
  it('cash, card and transfer for a plain sale', () => {
    expect(refundMethods(base as never)).toEqual(['cash', 'card', 'transfer']);
  });
  it('adds points for a known customer and the gift card that paid', () => {
    const sale = { ...base, customer_id: 'c1', payments: [{ method: 'gift_card', amount: 1600, tendered: null, change: null }] };
    expect(refundMethods(sale as never)).toEqual(['cash', 'card', 'transfer', 'points', 'gift_card']);
  });
});
