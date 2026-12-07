import { Button, Card, Chip, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { CancelDialog } from '../lib/CancelDialog';
import { formatQty, parseQty } from '../stock/qty';
import { TRANSFER_TONE, useTransfer, type Transfer } from './api';

/** M11.7: one transfer: send it, then confirm what arrived (a shortage stays on the line). */
export function TransferPage() {
  const { t } = useTranslation();
  const { transferId = '' } = useParams();
  const transfer = useTransfer(transferId);
  const client = useQueryClient();
  const [got, setGot] = useState<Record<string, string>>({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function post(path: string, body?: unknown) {
    setBusy(true);
    setError('');
    try {
      client.setQueryData(['transfers', 'one', transferId], await api<Transfer>(path, { method: 'POST', body }));
      await client.invalidateQueries({ queryKey: ['transfers', 'list'] });
      await client.invalidateQueries({ queryKey: ['stock'] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  const data = transfer.data;
  async function receive() {
    if (!data) return;
    const lines = [];
    for (const l of data.lines) {
      const text = (got[l.product_id] ?? formatQty(l.qty_milli, l.by_weight)).trim();
      const qty = text === '0' ? 0 : parseQty(text, l.by_weight);
      if (qty === null) {
        setError(t(l.by_weight ? 'stock.qtyWeightError' : 'stock.qtyError'));
        return;
      }
      lines.push({ product_id: l.product_id, qty_milli: qty });
    }
    await post(`/transfers/${transferId}/receive`, { lines });
  }

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/transfers" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('transfers.back')}</Link>
      {transfer.isError ? (
        <p role="status" className="text-text">{transfer.error.message}</p>
      ) : !data ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-10" /><Skeleton className="h-40" /></div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="text-2xl text-text">{t('transfers.one', { number: data.number })}</h1>
            <Chip tone={TRANSFER_TONE[data.status]}>{t(`transfers.status.${data.status}`)}</Chip>
          </div>
          <p className="text-text-muted wrap-break-word">{t('transfers.route', { from: data.from_branch, to: data.to_branch })}</p>
          <p className="text-sm text-text-muted">{t(`transfers.hint.${data.status}`)}</p>
          {data.cancel_reason ? <p className="text-text wrap-break-word">{t('cancel.shown', { reason: data.cancel_reason })}</p> : null}
          <Card>
            <ul className="flex flex-col divide-y divide-border">
              {data.lines.map((l) => (
                <li key={l.product_id} className="flex flex-col gap-2 py-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium text-text wrap-break-word">{l.name}</span>
                    <span className="text-sm tabular-nums text-text-muted">{t('transfers.sentQty', { qty: formatQty(l.qty_milli, l.by_weight) })}</span>
                  </div>
                  {data.status === 'sent' ? (
                    <TextField label={t('transfers.gotFrom', { name: l.name })} inputMode="decimal" dir="ltr"
                      value={got[l.product_id] ?? formatQty(l.qty_milli, l.by_weight)}
                      onChange={(e) => { setGot({ ...got, [l.product_id]: e.target.value }); setError(''); }} />
                  ) : null}
                  {l.received_milli !== null ? (
                    <span className="flex flex-wrap gap-x-4 text-sm tabular-nums text-text">
                      <span>{t('transfers.receivedQty', { qty: formatQty(l.received_milli, l.by_weight) })}</span>
                      {l.shortage_milli ? <span className="text-danger">{t('transfers.shortage', { qty: formatQty(l.shortage_milli, l.by_weight) })}</span> : null}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          </Card>
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          {data.status === 'requested' || data.status === 'sent' ? (
            <div className="flex flex-wrap items-center gap-3">
              {data.status === 'requested' ? (
                <Button loading={busy} onClick={() => void post(`/transfers/${transferId}/send`)}>{t('transfers.send')}</Button>
              ) : (
                <Button loading={busy} onClick={() => void receive()}>{t('transfers.confirm')}</Button>
              )}
              <CancelDialog title={t('transfers.cancel')} onCancel={async (reason) => {
                client.setQueryData(['transfers', 'one', transferId], await api<Transfer>(`/transfers/${transferId}/cancel`, { method: 'POST', body: { reason } }));
                await client.invalidateQueries({ queryKey: ['transfers', 'list'] });
                await client.invalidateQueries({ queryKey: ['stock'] });
              }} />
            </div>
          ) : null}
        </>
      )}
    </main>
  );
}
