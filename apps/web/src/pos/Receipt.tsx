import { Printer } from '@phosphor-icons/react';
import { Button, Card, Money, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { useLogoUrl } from '../lib/logo';
import { useConfig } from '../renderer/data';
import { formatDateTime, formatHijri } from '../renderer/format';
import type { Invoice, Sale } from './api';
import { formatKilos } from './weigh';
import { receiptLayout, type ReceiptLayout } from './layout';

const METHODS = ['cash', 'card', 'transfer'] as const;
type RefundMethod = (typeof METHODS)[number] | 'points' | 'gift_card';

/** M12.5: «نقاط» for a known customer; «بطاقة هدية» when a gift card paid (it goes back on it). */
export function refundMethods(sale: Sale): RefundMethod[] {
  return [
    ...METHODS,
    ...(sale.customer_id ? (['points'] as const) : []),
    ...(sale.payments.some((p) => p.method === 'gift_card') ? (['gift_card'] as const) : []),
  ];
}

export function InvoiceView({ invoice, payments, layout = receiptLayout(undefined), reviewQrSvg, logoUrl }: {
  invoice: Invoice;
  payments?: Sale['payments'];
  layout?: ReceiptLayout;
  reviewQrSvg?: string;
  logoUrl?: string | null;
}) {
  const { t } = useTranslation();
  const credit = invoice.kind === 'credit_note';
  return (
    <article className="receipt mx-auto flex w-full max-w-sm flex-col gap-3 rounded-card border border-border bg-surface p-5 text-sm text-text">
      <header className="flex flex-col items-center gap-1 text-center">
        {logoUrl ? <img src={logoUrl} alt={t('designer.logo.alt')} className="mb-1 h-16 w-auto max-w-40 object-contain" /> : null}
        <p className="font-display text-xl">{invoice.seller.name}</p>
        {layout.showBranch ? <p className="text-text-muted">{invoice.seller.branch}</p> : null}
        {invoice.seller.vat_number ? <p>{t('pos.vatNumber')}: <span className="tabular" dir="ltr">{invoice.seller.vat_number}</span></p> : null}
        {layout.showCrNumber && invoice.seller.cr_number ? <p>{t('pos.crNumber')}: <span className="tabular" dir="ltr">{invoice.seller.cr_number}</span></p> : null}
        <h2 className="mt-2 text-lg font-semibold">{credit ? t('pos.creditNoteTitle') : t('pos.receiptTitle')}</h2>
        <p>{t('pos.invoiceNo')}: <span className="tabular">{invoice.number}</span></p>
        <p className="tabular">{formatDateTime(invoice.issued_at)}</p>
        <p className="text-text-muted">{formatHijri(invoice.issued_at)}</p>
      </header>
      <table className="w-full border-collapse">
        <tbody>
          {invoice.lines.map((line, i) => (
            <tr key={i} className="border-t border-border align-top">
              <td className="py-2">
                <p>{line.name}</p>
                <p className="tabular text-text-muted">
                  {t('pos.line', { qty: line.qty_milli % 1000 ? t('pos.kilos', { kg: formatKilos(line.qty_milli) }) : line.qty_milli / 1000, price: (line.unit_price / 100).toFixed(2) })}
                </p>
              </td>
              <td className="py-2 text-end"><Money halalas={line.gross} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <dl className="flex flex-col gap-1 border-t border-border pt-2">
        <div className="flex justify-between"><dt>{t('pos.subtotal')}</dt><dd><Money halalas={invoice.net} /></dd></div>
        <div className="flex justify-between"><dt>{t('pos.vat')}</dt><dd><Money halalas={invoice.vat} /></dd></div>
        <div className="flex justify-between text-base font-semibold"><dt>{t('pos.total')}</dt><dd><Money halalas={invoice.gross} /></dd></div>
        {(layout.showPayments ? payments ?? [] : []).map((p, i) => (
          <div key={i} className="flex justify-between text-text-muted">
            <dt>{t(`pos.${p.method}`)}</dt>
            <dd className="flex gap-3"><Money halalas={p.tendered ?? p.amount} />{p.change ? <span>{t('pos.change')}: <Money halalas={p.change} /></span> : null}</dd>
          </div>
        ))}
      </dl>
      {credit && invoice.reason ? <p className="text-text-muted">{invoice.reason}</p> : null}
      {invoice.zatca?.qr_svg ? (
        // Server-generated SVG (segno) from the signed TLV payload; contains no user markup.
        <div role="img" aria-label={t('zatca.qr')} className="mx-auto w-40 [&_svg]:h-auto [&_svg]:w-full"
          dangerouslySetInnerHTML={{ __html: invoice.zatca.qr_svg }} />
      ) : null}
      {layout.footer ? <p className="text-center">{layout.footer}</p> : null}
      {reviewQrSvg ? (
        // M7.7b: server-generated SVG (segno) of the owner's https review link; contains no user markup.
        <div className="flex flex-col items-center gap-1">
          <div role="img" aria-label={t('pos.reviewQr')} className="w-28 [&_svg]:h-auto [&_svg]:w-full"
            dangerouslySetInnerHTML={{ __html: reviewQrSvg }} />
          <p className="text-text-muted">{t('pos.reviewQr')}</p>
        </div>
      ) : null}
    </article>
  );
}

function RefundForm({ sale, onDone }: { sale: Sale; onDone: (note: Invoice) => void }) {
  const { t } = useTranslation();
  const [qty, setQty] = useState<Record<string, number>>({});
  const [reason, setReason] = useState('');
  const [method, setMethod] = useState<RefundMethod>('cash');
  const methods = refundMethods(sale);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function submit() {
    const items = Object.entries(qty).filter(([, q]) => q > 0).map(([id, q]) => ({ order_item_id: id, qty_milli: q * 1000 }));
    if (items.length === 0) return setError(t('pos.refundNone'));
    if (!reason.trim()) return setError(t('errors.required'));
    setBusy(true);
    setError(undefined);
    try {
      const res = await api<{ credit_note: Invoice }>(`/sales/${sale.id}/refund`, { method: 'POST', body: { reason, method, items } });
      onDone(res.credit_note);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mx-auto flex w-full max-w-sm flex-col gap-3">
      <h2 className="text-lg font-semibold text-text">{t('pos.refundTitle')}</h2>
      {sale.items.map((item) => {
        const left = (item.qty_milli - item.refunded_qty_milli) / 1000;
        return (
          <TextField key={item.id} label={t('pos.refundQty', { name: item.name })} inputMode="numeric" dir="ltr"
            hint={t('pos.refundUpTo', { count: left })} value={qty[item.id] ?? ''}
            onChange={(e) => setQty((q) => ({ ...q, [item.id]: Number(e.target.value) || 0 }))} />
        );
      })}
      <TextField label={t('pos.refundReason')} value={reason} onChange={(e) => setReason(e.target.value)} required />
      <div role="radiogroup" aria-label={t('pos.refundMethod')} className="grid grid-cols-3 gap-2">
        {methods.map((m) => (
          <button key={m} type="button" role="radio" aria-checked={method === m} onClick={() => setMethod(m)}
            className="min-h-11 rounded-button border border-border-input text-sm text-text aria-checked:border-primary aria-checked:bg-primary-tint aria-checked:text-primary">
            {t(`pos.${m}`)}
          </button>
        ))}
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <Button variant="danger" loading={busy} onClick={submit}>{t('pos.confirmRefund')}</Button>
    </Card>
  );
}

export function Receipt({ sale, onNewSale }: { sale: Sale; onNewSale: () => void }) {
  const { t } = useTranslation();
  const canRefund = useSession((s) => s.me?.permissions.includes('pos.refund') ?? false);
  const [refunding, setRefunding] = useState(false);
  const [creditNote, setCreditNote] = useState<Invoice | null>(null);
  const layout = receiptLayout(useConfig().data?.config);
  const logoUrl = useLogoUrl();

  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="sr-only">{creditNote ? t('pos.creditNoteTitle') : t('pos.receiptTitle')}</h1>
      <p role="status" className="text-center text-success">{creditNote ? t('pos.refunded') : t('pos.sold')}</p>
      <InvoiceView invoice={creditNote ?? sale.invoice} payments={creditNote ? undefined : sale.payments}
        layout={layout} reviewQrSvg={creditNote ? undefined : sale.review_qr_svg} logoUrl={logoUrl} />
      {refunding && !creditNote ? (
        <RefundForm sale={sale} onDone={(note) => { setCreditNote(note); setRefunding(false); }} />
      ) : null}
      <div className="no-print mx-auto flex w-full max-w-sm flex-wrap gap-2">
        <Button variant="secondary" icon={<Printer aria-hidden className="size-5" />} onClick={() => window.print()}>{t('pos.print')}</Button>
        <Button
          variant="secondary"
          onClick={() => {
            void api('/devices/print-receipt', {
              method: 'POST',
              body: {
                invoice_number: sale.invoice.number,
                issued_at: sale.invoice.issued_at,
                lines: sale.items.map((it) => ({
                  name: it.name,
                  qty_label: String(it.qty_milli / 1000),
                  total_label: `${(it.gross / 100).toFixed(2)} ${t('billing.currency')}`,
                })),
                subtotal_label: `${(sale.invoice.net / 100).toFixed(2)} ${t('billing.currency')}`,
                vat_label: `${(sale.invoice.vat / 100).toFixed(2)} ${t('billing.currency')}`,
                total_label: `${(sale.invoice.gross / 100).toFixed(2)} ${t('billing.currency')}`,
              },
            }).catch(() => {});
          }}
        >
          {t('pos.thermalPrint')}
        </Button>
        {canRefund && !creditNote && !refunding ? <Button variant="ghost" onClick={() => setRefunding(true)}>{t('pos.refund')}</Button> : null}
        <Button size="lg" className="flex-1" onClick={onNewSale}>{t('pos.newSale')}</Button>
      </div>
    </main>
  );
}
