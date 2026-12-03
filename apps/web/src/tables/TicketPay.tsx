import { Button, Money, TextField } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Ticket } from './api';

export interface TicketPayment {
  total: number;
  itemIds?: string[];
  shares?: number[];
}

const MODES = ['all', 'items', 'equal'] as const;
type Mode = (typeof MODES)[number];

/** Equal shares in halalas; the leftover halalas go to the first people. */
export function equalShares(total: number, people: number): number[] {
  const base = Math.floor(total / people);
  return Array.from({ length: people }, (_, i) => base + (i < total - base * people ? 1 : 0));
}

/** M10.4 (PRD 13.2): pay all, by items (one invoice per person) or equally (one invoice). */
export function TicketPay({ ticket, onContinue, onCancel }: {
  ticket: Ticket;
  onContinue: (payment: TicketPayment) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const unpaid = ticket.items.filter((i) => !i.paid);
  const [mode, setMode] = useState<Mode>('all');
  const [picked, setPicked] = useState<string[]>([]);
  const [peopleText, setPeopleText] = useState('2');
  const people = Number(peopleText);
  const peopleOk = Number.isInteger(people) && people >= 2 && people <= 12;
  const pickedTotal = unpaid.filter((i) => picked.includes(i.id)).reduce((sum, i) => sum + i.gross, 0);
  const shares = peopleOk ? equalShares(ticket.due, people) : [];
  const ready = mode === 'all' || (mode === 'items' ? picked.length > 0 : peopleOk);

  function next() {
    if (mode === 'items') onContinue({ total: pickedTotal, itemIds: picked });
    else if (mode === 'equal') onContinue({ total: ticket.due, shares });
    else onContinue({ total: ticket.due });
  }

  return (
    <section aria-label={t('tables.pay.title')} className="flex max-w-xl flex-col gap-4 rounded-card border border-border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-text">{t('tables.pay.title')}</h2>
        <span className="flex items-baseline gap-2 text-text"><span className="text-text-muted">{t('tables.pay.due')}</span><Money halalas={ticket.due} /></span>
      </div>
      <fieldset className="flex flex-wrap gap-3">
        <legend className="sr-only">{t('tables.pay.how')}</legend>
        {MODES.map((m) => (
          <label key={m} className="inline-flex min-h-11 items-center gap-2 rounded-button border border-border-input px-3 text-text has-[:checked]:border-primary has-[:checked]:bg-primary-tint">
            <input type="radio" name="ticket-pay" className="size-5 accent-primary" checked={mode === m} onChange={() => setMode(m)} />
            {t(`tables.pay.${m}`)}
          </label>
        ))}
      </fieldset>
      {mode === 'items' ? (
        <ul className="flex flex-col gap-1">
          {unpaid.map((item) => (
            <li key={item.id}>
              <label className="flex min-h-11 items-center justify-between gap-3 text-text">
                <span className="inline-flex items-center gap-3">
                  <input type="checkbox" className="size-5 accent-primary" checked={picked.includes(item.id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, item.id] : picked.filter((x) => x !== item.id))} />
                  <span className="wrap-break-word">{item.name}</span>
                </span>
                <Money halalas={item.gross} />
              </label>
            </li>
          ))}
        </ul>
      ) : null}
      {mode === 'equal' ? (
        <div className="flex flex-col gap-2">
          <TextField label={t('tables.pay.people')} inputMode="numeric" dir="ltr" value={peopleText}
            error={peopleOk ? undefined : t('tables.pay.peopleError')} onChange={(e) => setPeopleText(e.target.value)} />
          {peopleOk ? (
            <p className="flex items-baseline justify-between text-text">
              <span className="text-text-muted">{t('tables.pay.each')}</span>
              <Money halalas={shares[0] ?? 0} className="text-lg font-semibold" />
            </p>
          ) : null}
        </div>
      ) : null}
      <p className="flex items-baseline justify-between border-t border-border pt-3 font-semibold text-text">
        <span>{t('pos.total')}</span>
        <Money halalas={mode === 'items' ? pickedTotal : ticket.due} />
      </p>
      <div className="flex flex-col gap-2">
        <Button size="pos" disabled={!ready} onClick={next}>{t('tables.pay.continue')}</Button>
        <Button variant="ghost" onClick={onCancel}>{t('actions.cancel')}</Button>
      </div>
    </section>
  );
}
