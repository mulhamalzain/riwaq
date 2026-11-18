import { Button, Card, Dialog, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api } from '../lib/api';
import { formatDateTime } from '../renderer/format';
import { useCurrentShift, useRefreshPos, type ShiftReport } from './api';

const DENOMINATIONS = [50000, 20000, 10000, 5000, 1000, 500, 100, 50, 25, 10]; // halalas

function Report({ report }: { report: ShiftReport }) {
  const { t } = useTranslation();
  const rows: [string, number | null][] = [
    [t('pos.openingFloat'), report.opening_float],
    [t('pos.salesTotal'), report.sales_gross],
    [t('pos.cashIn'), report.cash_in],
    [t('pos.cashOut'), report.cash_out],
    [t('pos.cashRefunds'), report.cash_refunds],
    [t('pos.expected'), report.expected_cash],
    [t('pos.counted'), report.counted_cash],
    [t('pos.variance'), report.variance],
  ];
  return (
    <Card className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold text-text">{t('pos.shiftReport')}</h2>
      <p className="text-sm text-text-muted">{formatDateTime(report.opened_at)}{report.closed_at ? ` — ${formatDateTime(report.closed_at)}` : ''}</p>
      <dl className="flex flex-col gap-1">
        <div className="flex justify-between"><dt>{t('pos.salesCount')}</dt><dd className="tabular">{report.sales_count}</dd></div>
        {rows.map(([label, value]) => value === null ? null : (
          <div key={label} className="flex justify-between"><dt>{label}</dt><dd><Money halalas={value} /></dd></div>
        ))}
      </dl>
      <h3 className="pt-2 text-base font-semibold text-text">{t('pos.byMethod')}</h3>
      <dl className="flex flex-col gap-1">
        {Object.entries(report.by_method).map(([method, amount]) => (
          <div key={method} className="flex justify-between"><dt>{t(`pos.${method}`)}</dt><dd><Money halalas={amount} /></dd></div>
        ))}
      </dl>
    </Card>
  );
}

export function ShiftClosePage() {
  const { t } = useTranslation();
  const shift = useCurrentShift();
  const refresh = useRefreshPos();
  const id = shift.data?.shift?.id;
  const report = useQuery({ queryKey: ['shift-report', id], enabled: Boolean(id), queryFn: () => api<ShiftReport>(`/shifts/${id}/report`) });
  const [counts, setCounts] = useState<Record<number, number>>({});
  const [closed, setClosed] = useState<ShiftReport | null>(null);
  const [error, setError] = useState<string>();
  const counted = DENOMINATIONS.reduce((sum, d) => sum + d * (counts[d] ?? 0), 0);

  async function close() {
    try {
      const body = { denominations: Object.fromEntries(Object.entries(counts).filter(([, n]) => n > 0)) };
      setClosed(await api<ShiftReport>(`/shifts/${id}/close`, { method: 'POST', body }));
      void refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  if (closed) {
    return (
      <main className="mx-auto flex max-w-md flex-col gap-4 p-4">
        <h1 className="text-2xl text-text">{t('pos.closed')}</h1>
        <Report report={closed} />
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => window.print()}>{t('pos.print')}</Button>
          <Link to="/pos" className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 text-on-primary">{t('pos.openShift')}</Link>
        </div>
      </main>
    );
  }
  if (shift.isPending || (id && report.isPending)) return <div className="p-6"><Skeleton className="h-40" /></div>;
  if (!id || !report.data) {
    return <main className="p-6"><h1 className="text-2xl text-text">{t('pos.closeShiftTitle')}</h1><Link to="/pos" className="text-primary underline">{t('pos.openShift')}</Link></main>;
  }

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 p-4">
      <div>
        <h1 className="text-2xl text-text">{t('pos.closeShiftTitle')}</h1>
        <p className="text-text-muted">{t('pos.closeShiftIntro')}</p>
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {DENOMINATIONS.map((d) => (
          <TextField key={d} label={t('pos.denomination', { value: d >= 100 ? d / 100 : (d / 100).toFixed(2) })} inputMode="numeric" dir="ltr"
            value={counts[d] ?? ''} onChange={(e) => setCounts((c) => ({ ...c, [d]: Math.max(0, Math.floor(Number(e.target.value) || 0)) }))} />
        ))}
      </div>
      <Card className="flex flex-col gap-1">
        <p className="flex justify-between"><span>{t('pos.counted')}</span><Money halalas={counted} /></p>
        <p className="flex justify-between"><span>{t('pos.expected')}</span><Money halalas={report.data.expected_cash} /></p>
        <p className="flex justify-between font-semibold"><span>{t('pos.variance')}</span><Money halalas={counted - report.data.expected_cash} /></p>
      </Card>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <Dialog trigger={<Button size="pos">{t('pos.closeShift')}</Button>} title={t('pos.closeShiftTitle')}
        description={t('pos.closeConfirm')} confirmLabel={t('pos.closeShift')} cancelLabel={t('actions.cancel')} onConfirm={close} />
    </main>
  );
}
