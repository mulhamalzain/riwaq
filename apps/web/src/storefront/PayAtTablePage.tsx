import { Button, Card, Chip, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { roundHalfUp } from '../pos/money';
import { parseRiyals } from '../renderer/format';
import { useTableBill, type TablePaymentReceipt } from './api';
import { formatPublicNumber, formatPublicPrice } from './format';

const TIP_PERCENTS = [0, 5, 10, 15] as const;
const SPLIT_MODES = [
  ['all', 'splitAll'],
  ['items', 'splitItems'],
  ['equal', 'splitEqual'],
] as const;

/** M13.4 (PRD 13.7 «الدفع على الطاولة»): guest scans table QR, splits bill, adds tip, pays. */
export function PayAtTablePage() {
  const { t } = useTranslation();
  const { slug = '', tableId = '' } = useParams();
  const query = useTableBill(slug, tableId);
  const client = useQueryClient();

  const [mode, setMode] = useState<'all' | 'items' | 'equal'>('all');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [people, setPeople] = useState(2);
  const [tipPct, setTipPct] = useState<number | 'custom'>(0);
  const [customTip, setCustomTip] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [receipt, setReceipt] = useState<TablePaymentReceipt | null>(null);

  const bill = query.data;
  const eastern = bill?.eastern_digits ?? false;

  const baseAmount = useMemo(() => {
    if (!bill || !bill.has_open_bill) return 0;
    if (mode === 'all') return bill.due;
    if (mode === 'items') {
      const sum = bill.items
        .filter((i) => !i.paid && selectedIds.includes(i.id))
        .reduce((acc, i) => acc + i.gross, 0);
      return Math.min(bill.due, sum);
    }
    const unpaidTotal = bill.items.filter((i) => !i.paid).reduce((acc, i) => acc + i.gross, 0);
    return Math.min(bill.due, Math.max(1, roundHalfUp(unpaidTotal, people)));
  }, [bill, mode, people, selectedIds]);

  const tipHalalas = useMemo(() => {
    if (tipPct === 'custom') {
      const parsed = parseRiyals(customTip || '0');
      return parsed !== null && parsed >= 0 ? parsed : -1;
    }
    return roundHalfUp(baseAmount * tipPct, 100);
  }, [baseAmount, customTip, tipPct]);

  function toggleItem(id: string) {
    setError('');
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function pay() {
    if (!bill || busy) return;
    setError('');
    if (mode === 'items' && selectedIds.length === 0) {
      setError(t('payAtTable.pickItemsError'));
      return;
    }
    if (tipHalalas < 0) {
      setError(t('payAtTable.tipError'));
      return;
    }
    setBusy(true);
    try {
      const res = await api<TablePaymentReceipt>(
        `/public/s/${encodeURIComponent(slug)}/tables/${encodeURIComponent(tableId)}/pay`,
        {
          method: 'POST',
          body: {
            mode,
            item_ids: mode === 'items' ? selectedIds : [],
            people: mode === 'equal' ? people : 2,
            tip_halalas: tipHalalas,
            idempotency_key: crypto.randomUUID(),
          },
        },
      );
      setReceipt(res);
      await client.invalidateQueries({ queryKey: ['storefront', 'table-bill', slug, tableId] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  if (query.isLoading) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4" aria-busy="true">
        <Skeleton className="h-44 w-full" />
      </main>
    );
  }

  if (query.isError || !bill) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
        <Card className="flex flex-col gap-3">
          <h1 className="text-2xl font-semibold text-text">{t('publicMenu.notFoundTitle')}</h1>
          <Button variant="secondary" onClick={() => void query.refetch()}>{t('views.retry')}</Button>
        </Card>
      </main>
    );
  }

  if (receipt) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
        <Card className="flex flex-col gap-4">
          <h1 className="text-2xl font-semibold text-success">{t('payAtTable.receiptTitle')}</h1>
          <p className="text-sm text-text-muted">{receipt.table_name}</p>
          <div className="flex flex-col gap-2 border-t border-border pt-3 text-sm">
            <div className="flex justify-between">
              <span className="text-text-muted">{t('payAtTable.receiptNumber')}</span>
              <span dir="ltr" className="font-semibold text-text">{receipt.receipt_number}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-text-muted">{t('payAtTable.amountPaid')}</span>
              <span dir="ltr" className="tabular-nums text-text">
                {formatPublicPrice(receipt.amount_halalas, eastern)} {t('publicMenu.currency')}
              </span>
            </div>
            {receipt.tip_halalas > 0 ? (
              <div className="flex justify-between">
                <span className="text-text-muted">{t('payAtTable.tipPaid')}</span>
                <span dir="ltr" className="tabular-nums text-text">
                  {formatPublicPrice(receipt.tip_halalas, eastern)} {t('publicMenu.currency')}
                </span>
              </div>
            ) : null}
            <div className="flex justify-between border-t border-border pt-2 text-base font-semibold text-text">
              <span>{t('payAtTable.totalPaid')}</span>
              <span dir="ltr" className="tabular-nums">
                {formatPublicPrice(receipt.total_paid_halalas, eastern)} {t('publicMenu.currency')}
              </span>
            </div>
            {!receipt.ticket_closed ? (
              <div className="flex justify-between text-warning">
                <span>{t('payAtTable.remainingDue')}</span>
                <span dir="ltr" className="tabular-nums">
                  {formatPublicPrice(receipt.remaining_due, eastern)} {t('publicMenu.currency')}
                </span>
              </div>
            ) : (
              <p className="text-sm text-success">{t('payAtTable.tableClosed')}</p>
            )}
          </div>
          <div className="flex flex-wrap gap-3">
            {!receipt.ticket_closed ? (
              <Button variant="secondary" onClick={() => setReceipt(null)}>
                {t('payAtTable.payNow')}
              </Button>
            ) : null}
            <Link
              to={`/s/${slug}?table=${tableId}`}
              className="inline-flex min-h-11 items-center rounded-button border border-border px-4 text-text hover:bg-surface-2"
            >
              {t('payAtTable.backToMenu')}
            </Link>
          </div>
        </Card>
      </main>
    );
  }

  if (!bill.has_open_bill) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
        <Card className="flex flex-col gap-3">
          <h1 className="text-2xl font-semibold text-text">{t('payAtTable.noBillTitle')}</h1>
          <p className="text-text-muted">{t('payAtTable.noBillText')}</p>
          <div>
            <Link
              to={`/s/${slug}?table=${tableId}`}
              className="inline-flex min-h-11 items-center rounded-button border border-border px-4 text-text hover:bg-surface-2"
            >
              {t('payAtTable.backToMenu')}
            </Link>
          </div>
        </Card>
      </main>
    );
  }

  const totalToPay = baseAmount + Math.max(0, tipHalalas);

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold text-text">
          {t('payAtTable.title', { table: bill.table_name })}
        </h1>
        {bill.ticket_number ? (
          <Chip tone="info">{t('payAtTable.ticket', { number: bill.ticket_number })}</Chip>
        ) : null}
      </div>

      <Card className="flex flex-col gap-3">
        <ul className="flex flex-col gap-2">
          {bill.items.map((item) => (
            <li
              key={item.id}
              className={`flex items-center justify-between gap-2 border-b border-border pb-2 ${
                item.paid ? 'opacity-50' : ''
              }`}
            >
              <div className="flex items-center gap-2">
                {mode === 'items' && !item.paid ? (
                  <input
                    type="checkbox"
                    aria-label={item.name}
                    checked={selectedIds.includes(item.id)}
                    onChange={() => toggleItem(item.id)}
                    className="size-5 accent-primary"
                  />
                ) : null}
                <span className="text-text wrap-break-word">
                  {formatPublicNumber(Math.round(item.qty_milli / 1000), eastern)} × {item.name}
                </span>
                {item.paid ? <Chip tone="success">{t('payAtTable.paid')}</Chip> : null}
              </div>
              <span dir="ltr" className="tabular-nums text-text">
                {formatPublicPrice(item.gross, eastern)} {t('publicMenu.currency')}
              </span>
            </li>
          ))}
        </ul>

        <div className="flex flex-col gap-1 text-sm">
          <div className="flex justify-between text-text-muted">
            <span>{t('payAtTable.total')}</span>
            <span dir="ltr" className="tabular-nums">
              {formatPublicPrice(bill.total, eastern)} {t('publicMenu.currency')}
            </span>
          </div>
          <div className="flex justify-between text-base font-semibold text-text">
            <span>{t('payAtTable.due')}</span>
            <span dir="ltr" className="tabular-nums">
              {formatPublicPrice(bill.due, eastern)} {t('publicMenu.currency')}
            </span>
          </div>
        </div>
      </Card>

      <Card className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="text-sm font-medium text-text">{t('payAtTable.splitMode')}</legend>
          <div className="grid grid-cols-3 gap-2">
            {SPLIT_MODES.map(([val, key]) => (
              <button
                key={val}
                type="button"
                onClick={() => { setMode(val); setError(''); }}
                className={`min-h-11 rounded-button border px-2 py-2 text-sm font-medium ${
                  mode === val
                    ? 'border-primary bg-primary-tint text-primary'
                    : 'border-border bg-surface text-text hover:bg-surface-2'
                }`}
              >
                {t(`payAtTable.${key}`)}
              </button>
            ))}
          </div>
        </fieldset>

        {mode === 'equal' ? (
          <label className="flex items-center justify-between gap-3 text-sm text-text">
            <span>{t('payAtTable.people')}</span>
            <select
              aria-label={t('payAtTable.people')}
              value={people}
              onChange={(e) => setPeople(Number(e.target.value))}
              className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text"
            >
              {Array.from({ length: 11 }, (_, i) => i + 2).map((n) => (
                <option key={n} value={n}>{formatPublicNumber(n, eastern)}</option>
              ))}
            </select>
          </label>
        ) : null}

        <div className="flex flex-col gap-2">
          <span className="text-sm font-medium text-text">{t('payAtTable.tip')}</span>
          <div className="flex flex-wrap gap-2">
            {TIP_PERCENTS.map((pct) => (
              <button
                key={pct}
                type="button"
                onClick={() => setTipPct(pct)}
                className={`min-h-11 rounded-button border px-3 text-sm font-medium ${
                  tipPct === pct
                    ? 'border-primary bg-primary-tint text-primary'
                    : 'border-border bg-surface text-text hover:bg-surface-2'
                }`}
              >
                {pct === 0 ? t('payAtTable.tipNone') : `${pct}%`}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setTipPct('custom')}
              className={`min-h-11 rounded-button border px-3 text-sm font-medium ${
                tipPct === 'custom'
                  ? 'border-primary bg-primary-tint text-primary'
                  : 'border-border bg-surface text-text hover:bg-surface-2'
              }`}
            >
              {t('payAtTable.tipCustom')}
            </button>
          </div>
          {tipPct === 'custom' ? (
            <TextField
              label={t('payAtTable.tipCustom')}
              inputMode="decimal"
              dir="ltr"
              value={customTip}
              onChange={(e) => { setCustomTip(e.target.value); setError(''); }}
            />
          ) : null}
        </div>

        <div className="flex items-center justify-between border-t border-border pt-3 text-lg font-semibold text-text">
          <span>{t('payAtTable.amountDue')}</span>
          <span dir="ltr" className="tabular-nums text-primary">
            {formatPublicPrice(totalToPay, eastern)} {t('publicMenu.currency')}
          </span>
        </div>

        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}

        <Button disabled={busy || baseAmount <= 0} onClick={() => void pay()}>
          {busy ? t('payAtTable.paying') : t('payAtTable.payNow')}
        </Button>

        <Link to={`/s/${slug}?table=${tableId}`} className="text-center text-sm font-medium text-primary underline">
          {t('payAtTable.backToMenu')}
        </Link>
      </Card>
    </main>
  );
}
