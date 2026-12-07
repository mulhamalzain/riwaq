import { Button, Card, Chip, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { CancelDialog } from '../lib/CancelDialog';
import { parseRiyals } from '../renderer/format';
import { formatQty, parseQty } from '../stock/qty';
import { STATUS_TONE } from './PurchasesPage';
import { usePurchase, type PurchaseOrder } from './api';

/** M11.6: one purchase order: receive what arrived (in parts if needed) and pay the supplier. */
export function PurchasePage() {
  const { t } = useTranslation();
  const { orderId = '' } = useParams();
  const order = usePurchase(orderId);
  const client = useQueryClient();
  const [now, setNow] = useState<Record<string, string>>({});
  const [amount, setAmount] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState<'receive' | 'pay' | null>(null);

  async function send(kind: 'receive' | 'pay', path: string, body: unknown, message: string) {
    setBusy(kind);
    setError('');
    setNotice('');
    try {
      client.setQueryData(['purchases', 'order', orderId], await api<PurchaseOrder>(path, { method: 'POST', body }));
      await client.invalidateQueries({ queryKey: ['purchases'], refetchType: 'none' });
      await client.invalidateQueries({ queryKey: ['stock'] });
      setNotice(message);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    } finally {
      setBusy(null);
    }
  }

  const data = order.data;
  async function receive() {
    if (!data) return;
    const lines = [];
    for (const l of data.lines) {
      const text = (now[l.product_id] ?? '').trim();
      if (!text) continue;
      const qty = parseQty(text, l.by_weight);
      if (qty === null) {
        setError(t(l.by_weight ? 'stock.qtyWeightError' : 'stock.qtyError'));
        return;
      }
      lines.push({ product_id: l.product_id, qty_milli: qty });
    }
    if (lines.length === 0) {
      setError(t('purchases.nothingReceived'));
      return;
    }
    if (await send('receive', `/purchases/${orderId}/receive`, { lines }, t('purchases.received'))) setNow({});
  }

  async function pay() {
    const value = parseRiyals(amount);
    if (value === null || value <= 0) {
      setError(t('credit.amountError'));
      return;
    }
    if (await send('pay', `/purchases/${orderId}/payments`, { amount: value }, t('purchases.paidDone'))) setAmount('');
  }

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/purchases" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('purchases.back')}</Link>
      {order.isError ? (
        <p role="status" className="text-text">{order.error.message}</p>
      ) : !data ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-10" /><Skeleton className="h-40" /></div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="text-2xl text-text">{t('purchases.order', { number: data.number })}</h1>
            <Chip tone={STATUS_TONE[data.status]}>{t(`purchases.status.${data.status}`)}</Chip>
          </div>
          <p className="text-text-muted wrap-break-word">{t('purchases.from', { name: data.supplier })}</p>
          {data.cancel_reason ? <p className="text-text wrap-break-word">{t('cancel.shown', { reason: data.cancel_reason })}</p> : null}
          <Card>
            <ul className="flex flex-col divide-y divide-border">
              {data.lines.map((l) => {
                const left = l.qty_milli - l.received_milli;
                return (
                  <li key={l.product_id} className="flex flex-col gap-2 py-3">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium text-text wrap-break-word">{l.name}</span>
                      <Money halalas={l.total} className="text-text" />
                    </div>
                    <span className="text-sm text-text-muted tabular-nums">
                      {t('purchases.receivedOf', { got: formatQty(l.received_milli, l.by_weight), of: formatQty(l.qty_milli, l.by_weight) })}
                    </span>
                    {left > 0 && data.status !== 'cancelled' ? (
                      <TextField label={t('purchases.receiveNow', { name: l.name })} inputMode="decimal" dir="ltr" value={now[l.product_id] ?? ''}
                        onChange={(e) => { setNow({ ...now, [l.product_id]: e.target.value }); setError(''); }} />
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </Card>
          {data.status === 'open' || data.status === 'partial' ? (
            <div className="flex flex-wrap items-center gap-3">
              <Button loading={busy === 'receive'} onClick={() => void receive()}>{t('purchases.receive')}</Button>
              {data.status === 'open' && data.paid === 0 ? (
                <CancelDialog title={t('purchases.cancel')} onCancel={async (reason) => {
                  client.setQueryData(['purchases', 'order', orderId], await api<PurchaseOrder>(`/purchases/${orderId}/cancel`, { method: 'POST', body: { reason } }));
                  await client.invalidateQueries({ queryKey: ['purchases'], refetchType: 'all' });
                }} />
              ) : null}
            </div>
          ) : null}
          <Card className="flex flex-col gap-3">
            <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 text-text">
              <p className="flex items-baseline gap-2"><span className="text-text-muted">{t('purchases.total')}</span><Money halalas={data.total} /></p>
              <p className="flex items-baseline gap-2"><span className="text-text-muted">{t('purchases.paid')}</span><Money halalas={data.paid} /></p>
              <p className="flex items-baseline gap-2"><span className="text-text-muted">{t('purchases.remainingFull')}</span><Money halalas={data.remaining} className="font-semibold" /></p>
            </div>
            {data.remaining > 0 && data.status !== 'cancelled' ? (
              <div className="flex flex-wrap items-end gap-3">
                <TextField label={t('purchases.payment')} inputMode="decimal" dir="ltr" value={amount} onChange={(e) => { setAmount(e.target.value); setError(''); }} />
                <Button variant="secondary" loading={busy === 'pay'} onClick={() => void pay()}>{t('purchases.pay')}</Button>
              </div>
            ) : null}
          </Card>
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
        </>
      )}
    </main>
  );
}
