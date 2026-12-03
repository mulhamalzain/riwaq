import { Button, Card, Chip, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { useCount, type CountLine, type CountStatus, type StockCount } from './api';
import { formatQty, parseQty } from './qty';

const TONE: Record<CountStatus, 'info' | 'warning' | 'success' | 'neutral'> = {
  open: 'info',
  submitted: 'warning',
  approved: 'success',
  cancelled: 'neutral',
};

function LineRow({ countId, line, editable, onSaved }: {
  countId: string;
  line: CountLine;
  editable: boolean;
  onSaved: (count: StockCount) => void;
}) {
  const { t } = useTranslation();
  const shown = line.counted_milli === null ? '' : formatQty(line.counted_milli, line.by_weight);
  const [value, setValue] = useState(shown);
  const [error, setError] = useState<string>();

  async function save() {
    if (value.trim() === shown) return;
    const qty = value.trim() === '0' ? 0 : parseQty(value, line.by_weight);
    if (qty === null) {
      setError(t(line.by_weight ? 'stock.qtyWeightError' : 'stock.qtyError'));
      return;
    }
    try {
      onSaved(await api<StockCount>(`/stock/counts/${countId}/lines/${line.product_id}`, { method: 'PUT', body: { counted_milli: qty } }));
      setError(undefined);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-medium text-text wrap-break-word">{line.name}</span>
        <span className="text-sm text-text-muted tabular-nums">{t('stock.count.expected', { qty: formatQty(line.expected_milli, line.by_weight) })}</span>
      </div>
      {editable ? (
        <TextField label={t('stock.count.found', { name: line.name })} inputMode="decimal" dir="ltr" value={value} error={error}
          onChange={(e) => { setValue(e.target.value); setError(undefined); }} onBlur={() => void save()} />
      ) : (
        <span className="text-text tabular-nums">{t('stock.count.foundValue', { qty: line.counted_milli === null ? '' : formatQty(line.counted_milli, line.by_weight) })}</span>
      )}
      {line.difference_milli !== null ? (
        <span className={`flex flex-wrap items-baseline gap-2 text-sm tabular-nums ${line.difference_milli < 0 ? 'text-danger' : 'text-text'}`}>
          {t('stock.count.difference', { qty: formatQty(line.difference_milli, line.by_weight) })}
          {line.value !== null && line.difference_milli !== 0 ? <Money halalas={line.value} /> : null}
        </span>
      ) : null}
    </li>
  );
}

/** M11.3 (PRD 13.5 «الجرد»): enter what is found, send it, and the approver turns it into stock. */
export function CountPage() {
  const { t } = useTranslation();
  const { countId = '' } = useParams();
  const count = useCount(countId);
  const client = useQueryClient();
  const canApprove = useSession((s) => s.me?.permissions.includes('inventory.approve') ?? false);
  const canEdit = useSession((s) => s.me?.permissions.includes('inventory.edit') ?? false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const update = (next: StockCount) => client.setQueryData(['stock', 'count', countId], next);

  async function step(path: 'submit' | 'approve') {
    setBusy(true);
    setError('');
    try {
      update(await api<StockCount>(`/stock/counts/${countId}/${path}`, { method: 'POST' }));
      await client.invalidateQueries({ queryKey: ['stock'], refetchType: 'none' });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  const data = count.data;
  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/stock" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('stock.count.back')}</Link>
      {count.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-10" /><Skeleton className="h-40" /></div>
      ) : count.isError || !data ? (
        <p role="status" className="text-text">{count.error?.message}</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h1 className="text-2xl text-text">{t('stock.count.title', { number: data.number })}</h1>
            <Chip tone={TONE[data.status]}>{t(`stock.count.status.${data.status}`)}</Chip>
          </div>
          <p className="text-sm text-text-muted">{t(data.status === 'open' ? 'stock.count.openHint' : 'stock.count.closedHint')}</p>
          <Card>
            <ul className="flex flex-col divide-y divide-border">
              {data.lines.map((line) => (
                <LineRow key={line.product_id} countId={data.id} line={line} editable={canEdit && data.status === 'open'} onSaved={update} />
              ))}
            </ul>
          </Card>
          <p className="flex flex-wrap items-baseline gap-2 text-text">
            <span className="text-text-muted">{t('stock.count.totalValue')}</span>
            <Money halalas={data.total_value} className="font-semibold" />
          </p>
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          {data.status === 'open' && canEdit ? (
            <Button loading={busy} onClick={() => void step('submit')} className="self-start">{t('stock.count.submit')}</Button>
          ) : null}
          {data.status === 'submitted' && canApprove ? (
            <Button loading={busy} onClick={() => void step('approve')} className="self-start">{t('stock.count.approve')}</Button>
          ) : null}
          {data.status === 'submitted' && !canApprove ? <p className="text-sm text-text-muted">{t('stock.count.waitApprover')}</p> : null}
        </>
      )}
    </main>
  );
}
