import { Button, Money, Skeleton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { useSession } from '../lib/session';
import { formatDateTime } from '../renderer/format';
import { useStatement, type CreditLine } from './api';

/** M9.5c: «كشف حساب» of one customer, ready to print (PRD 13.9). */
export function StatementPage() {
  const { t } = useTranslation();
  const { customerId = '' } = useParams();
  const shop = useSession((s) => s.me?.tenant.name ?? '');
  const statement = useStatement(customerId);
  const describe = (line: CreditLine) =>
    line.kind === 'payment' ? t('credit.kind.payment', { method: t(`pos.${line.method ?? 'cash'}`) }) : t(`credit.kind.${line.kind}`);

  if (statement.isPending) return <main className="p-6" aria-busy="true"><Skeleton className="h-10 w-1/2" /><Skeleton className="mt-4 h-40" /></main>;
  if (!statement.data) return <main className="p-6"><p role="status" className="text-text">{statement.error?.message ?? t('errors.unexpected')}</p></main>;
  const { customer, balance, lines } = statement.data;
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl text-text wrap-break-word">{t('credit.statementTitle', { name: customer.name })}</h1>
          <p className="text-text-muted wrap-break-word">{shop}</p>
          {customer.phone ? <p className="tabular text-text-muted" dir="ltr">{customer.phone}</p> : null}
        </div>
        <div className="flex flex-wrap gap-2 print:hidden">
          <Button onClick={() => window.print()}>{t('credit.print')}</Button>
          <Link to="/app/customers" className="inline-flex min-h-11 items-center text-primary underline">{t('credit.back')}</Link>
        </div>
      </div>
      {lines.length === 0 ? (
        <p className="text-text-muted">{t('credit.empty')}</p>
      ) : (
        <>
        {/* Phones: one card per line, nothing slides sideways. Wider screens and paper: the table. */}
        <ul className="flex flex-col gap-2 md:hidden print:hidden">
          {lines.map((l) => (
            <li key={l.id} className="flex flex-col gap-1 rounded-card border border-border bg-surface p-3 text-sm text-text">
              <p className="flex flex-wrap justify-between gap-x-3">
                <span className="font-medium wrap-break-word">{describe(l)}</span>
                <span className="tabular text-text-muted">{formatDateTime(l.at)}</span>
              </p>
              <dl className="grid grid-cols-3 gap-2">
                <div><dt className="text-text-muted">{t('credit.col.debit')}</dt><dd>{l.debit ? <Money halalas={l.debit} /> : null}</dd></div>
                <div><dt className="text-text-muted">{t('credit.col.credit')}</dt><dd>{l.credit ? <Money halalas={l.credit} /> : null}</dd></div>
                <div><dt className="text-text-muted">{t('credit.col.balance')}</dt><dd><Money halalas={l.balance} /></dd></div>
              </dl>
            </li>
          ))}
        </ul>
        <div className="rounded-card border border-border bg-surface max-md:hidden print:block">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="text-text-muted">
                <th scope="col" className="p-3 text-start font-medium">{t('credit.col.date')}</th>
                <th scope="col" className="p-3 text-start font-medium">{t('credit.col.what')}</th>
                <th scope="col" className="p-3 text-end font-medium">{t('credit.col.debit')}</th>
                <th scope="col" className="p-3 text-end font-medium">{t('credit.col.credit')}</th>
                <th scope="col" className="p-3 text-end font-medium">{t('credit.col.balance')}</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((l) => (
                <tr key={l.id} className="border-t border-border align-top text-text">
                  <td className="tabular p-3">{formatDateTime(l.at)}</td>
                  <td className="p-3 wrap-break-word">{describe(l)}</td>
                  <td className="p-3 text-end">{l.debit ? <Money halalas={l.debit} /> : null}</td>
                  <td className="p-3 text-end">{l.credit ? <Money halalas={l.credit} /> : null}</td>
                  <td className="p-3 text-end"><Money halalas={l.balance} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
      <p className="flex flex-wrap items-baseline justify-between gap-3 border-t border-border pt-3 text-lg text-text">
        <span className="font-semibold">{t('credit.balance')}</span>
        <Money halalas={balance} className="font-display text-3xl" />
      </p>
    </main>
  );
}
