import { Button, Card, Chip, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { formatDate, parseRiyals } from '../renderer/format';
import { groupCode, useGiftCards, type GiftCard } from './api';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';
const TONE = { active: 'success', empty: 'neutral', expired: 'danger' } as const;
const PAID_BY = ['cash', 'card', 'transfer'] as const;

function Status({ card }: { card: GiftCard }) {
  const { t } = useTranslation();
  return <Chip tone={TONE[card.status]}>{t(`gifts.status_${card.status}`)}</Chip>;
}

/** M12.3: sell a card at the till; cash goes into the open shift's drawer. */
function IssueCard() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [amount, setAmount] = useState('');
  const [months, setMonths] = useState('12');
  const [paid, setPaid] = useState<'cash' | 'card' | 'transfer'>('cash');
  const [error, setError] = useState('');
  const [issued, setIssued] = useState<GiftCard | null>(null);
  const [busy, setBusy] = useState(false);

  async function issue() {
    const halalas = parseRiyals(amount);
    if (halalas === null || halalas < 100 || halalas > 1_000_000) return setError(t('gifts.amountError'));
    setBusy(true);
    setError('');
    setIssued(null);
    try {
      const card = await api<GiftCard>('/gift-cards', {
        method: 'POST',
        body: { amount: halalas, paid_method: paid, valid_months: Number(months) },
      });
      await client.invalidateQueries({ queryKey: ['gift-cards'] });
      setIssued(card);
      setAmount('');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold text-text">{t('gifts.issue')}</h2>
      <div className="grid gap-3 sm:grid-cols-3">
        <TextField label={t('gifts.amount')} inputMode="decimal" dir="ltr" value={amount}
          onChange={(e) => { setAmount(e.target.value); setError(''); }} />
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('gifts.validity')}
          <select value={months} onChange={(e) => setMonths(e.target.value)} className={SELECT}>
            {['6', '12', '24'].map((m) => <option key={m} value={m}>{t(`gifts.months_${m}`)}</option>)}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('gifts.paidBy')}
          <select value={paid} onChange={(e) => setPaid(e.target.value as typeof paid)} className={SELECT}>
            {PAID_BY.map((m) => <option key={m} value={m}>{t(`pos.${m}`)}</option>)}
          </select>
        </label>
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <div role="status" aria-live="polite">
        {issued ? (
          <div className="flex flex-col gap-1 rounded-card border border-border bg-primary-tint p-4 text-text">
            <span>{t('gifts.issued')}</span>
            <span dir="ltr" className="font-display text-3xl tabular text-end text-primary">{groupCode(issued.code)}</span>
            <span className="flex flex-wrap gap-x-3 text-sm">
              <span>{t('gifts.balance')} <Money halalas={issued.balance} /></span>
              <span className="text-text-muted">{t('gifts.expires', { date: formatDate(issued.expires_at) })}</span>
            </span>
          </div>
        ) : null}
      </div>
      <div>
        <Button loading={busy} onClick={issue}>{t('gifts.confirm')}</Button>
      </div>
    </Card>
  );
}

/** Look a card up by its number (what the customer reads out). */
function Lookup() {
  const { t } = useTranslation();
  const [code, setCode] = useState('');
  const [card, setCard] = useState<GiftCard | null>(null);
  const [error, setError] = useState('');

  async function look() {
    const digits = code.replace(/\s/g, '');
    setCard(null);
    if (!/^\d{12}$/.test(digits)) return setError(t('pos.giftCodeError'));
    try {
      setCard(await api<GiftCard>(`/gift-cards/${digits}`));
      setError('');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold text-text">{t('gifts.lookup')}</h2>
      <div className="flex flex-wrap items-end gap-3">
        <TextField className="grow" label={t('gifts.code')} inputMode="numeric" dir="ltr" value={code}
          onChange={(e) => { setCode(e.target.value); setError(''); }} />
        <Button variant="secondary" onClick={look}>{t('gifts.lookupButton')}</Button>
      </div>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <div aria-live="polite">
        {card ? (
          <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-text">
            <span>{t('gifts.balance')} <Money halalas={card.balance} /></span>
            <Status card={card} />
            <span className="text-sm text-text-muted">{t('gifts.expires', { date: formatDate(card.expires_at) })}</span>
          </p>
        ) : null}
      </div>
    </Card>
  );
}

/** M12.3: «بطاقات الهدايا» — issue a card, check a balance, see the latest cards. */
export function GiftCardsPage() {
  const { t } = useTranslation();
  const cards = useGiftCards();

  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="text-2xl text-text">{t('gifts.title')}</h1>
      <p className="text-sm text-text-muted">{t('gifts.hint')}</p>
      <IssueCard />
      <Lookup />
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text">{t('gifts.recent')}</h2>
        {cards.isPending ? (
          <div aria-busy="true"><Skeleton className="h-24" /></div>
        ) : cards.isError ? (
          <p role="status" className="text-text">{cards.error.message}</p>
        ) : cards.data.items.length === 0 ? (
          <p className="text-text">{t('gifts.empty')}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {cards.data.items.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2">
                <span dir="ltr" className="tabular text-text">{groupCode(c.code)}</span>
                <span className="flex flex-wrap items-center gap-2">
                  <Money halalas={c.balance} />
                  <Status card={c} />
                  <span className="text-sm text-text-muted">{t('gifts.expires', { date: formatDate(c.expires_at) })}</span>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </main>
  );
}
