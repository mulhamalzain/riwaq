import { Button, Money } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { formatKilos } from '../pos/weigh';
import type { Ticket } from './api';

/** M10.1: what the table already ordered (earlier rounds), with «طلب الحساب». */
export function TicketPanel({ ticket, onBill, onPay, busy }: { ticket: Ticket; onBill: () => void; onPay: () => void; busy: boolean }) {
  const { t } = useTranslation();
  return (
    <section aria-label={t('tables.ordered')} className="flex flex-col gap-3 rounded-card border border-border bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold text-text">{t('tables.ordered')}</h2>
        <span className="text-sm text-text-muted">{t('tables.ticketNumber', { number: ticket.number })}</span>
      </div>
      <ul className="flex flex-col divide-y divide-border">
        {ticket.items.map((item) => (
          <li key={item.id} className={`flex flex-wrap items-baseline justify-between gap-2 py-2 ${item.paid ? 'text-text-muted' : 'text-text'}`}>
            <span className="flex flex-col">
              <span className="wrap-break-word">{item.name}</span>
              <span className="text-sm text-text-muted">
                {t('tables.itemLine', {
                  qty: item.qty_milli % 1000 ? t('pos.kilos', { kg: formatKilos(item.qty_milli) }) : item.qty_milli / 1000,
                  round: item.round,
                })}
                {item.note ? ` · ${item.note}` : ''}
                {item.paid ? ` · ${t('tables.pay.paid')}` : ''}
              </span>
            </span>
            <Money halalas={item.gross} />
          </li>
        ))}
      </ul>
      <p className="flex items-baseline justify-between border-t border-border pt-2 font-semibold text-text">
        <span>{t('pos.total')}</span>
        <Money halalas={ticket.total} />
      </p>
      {ticket.due < ticket.total ? (
        <p className="flex items-baseline justify-between text-text">
          <span className="text-text-muted">{t('tables.pay.due')}</span>
          <Money halalas={ticket.due} />
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {/* M10.4: pay all, by items or equally. */}
        <Button className="grow" onClick={onPay}>{t('tables.pay.title')}</Button>
        {ticket.bill_requested ? (
          <p className="self-center text-sm font-medium text-warning">{t('tables.status.bill')}</p>
        ) : (
          <Button variant="secondary" className="grow" loading={busy} onClick={onBill}>{t('tables.requestBill')}</Button>
        )}
      </div>
    </section>
  );
}
