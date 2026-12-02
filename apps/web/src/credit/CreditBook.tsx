import { Button, Card, Money, TextField } from '@riwaq/ui';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { parseRiyals } from '../renderer/format';
import { useRefreshCredit, useStatement } from './api';

const METHODS = ['cash', 'card', 'transfer'] as const;

/** M9.5c: on the customer's screen: what they owe, «تسجيل الدفعة», and the statement. */
export function CreditBook({ customerId }: { customerId: string }) {
  const { t } = useTranslation();
  const statement = useStatement(customerId);
  const refresh = useRefreshCredit();
  const canTake = useSession((s) => s.me?.permissions.includes('pos.sell') ?? false);
  const [amount, setAmount] = useState('');
  const [method, setMethod] = useState<(typeof METHODS)[number]>('cash');
  const [error, setError] = useState<string>();
  const [done, setDone] = useState('');
  const [busy, setBusy] = useState(false);
  if (!statement.data) return null;
  const balance = statement.data.balance;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setDone('');
    const value = parseRiyals(amount);
    if (value === null || value <= 0) {
      setError(t('credit.amountError'));
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await api(`/data/customers/${customerId}/credit-payments`, { method: 'POST', body: { amount: value, method } });
      setAmount('');
      setDone(t('credit.paid'));
      await refresh(customerId);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-label={t('credit.title')}>
      <Card className="flex flex-col gap-4 p-4 md:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-lg font-semibold text-text">{t('credit.title')}</h2>
          <p className="flex items-baseline gap-2 text-text">
            <span className="text-text-muted">{t('credit.balance')}</span>
            <Money halalas={balance} className="text-xl font-semibold" />
          </p>
        </div>
        {canTake && balance > 0 ? (
          <form noValidate onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <TextField label={t('credit.amount')} inputMode="decimal" dir="ltr" value={amount} error={error}
              onChange={(e) => { setAmount(e.target.value); setError(undefined); }} />
            <label className="flex flex-col gap-1 text-sm text-text">
              {t('credit.method')}
              <select value={method} onChange={(e) => setMethod(e.target.value as typeof method)}
                className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
                {METHODS.map((m) => <option key={m} value={m}>{t(`pos.${m}`)}</option>)}
              </select>
            </label>
            <Button type="submit" loading={busy}>{t('credit.pay')}</Button>
          </form>
        ) : null}
        <p role="status" className={done ? 'text-sm text-success' : 'sr-only'}>{done}</p>
        <Link to={`/statement/${customerId}`} className="inline-flex min-h-11 items-center self-start font-medium text-primary underline">
          {t('credit.statement')}
        </Link>
      </Card>
    </section>
  );
}
