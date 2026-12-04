import { Card, Chip, EmptyState, ShelfIllustration, Skeleton } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { TRANSFER_TONE, useTransfers } from './api';

/** M11.7 (PRD 13.5): transfers between branches, newest first. */
export function TransfersPage() {
  const { t } = useTranslation();
  const transfers = useTransfers();
  const list = transfers.data?.items ?? [];
  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/stock" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('stock.count.back')}</Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('transfers.title')}</h1>
        <Link to="/transfers/new" className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 font-medium text-on-primary">{t('transfers.new')}</Link>
      </div>
      {transfers.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : transfers.isError ? (
        <p role="status" className="text-text">{transfers.error.message}</p>
      ) : list.length === 0 ? (
        <Card><EmptyState illustration={<ShelfIllustration />} text={t('transfers.empty')} /></Card>
      ) : (
        <Card>
          <ul className="flex flex-col divide-y divide-border">
            {list.map((x) => (
              <li key={x.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
                <span className="flex flex-col">
                  <Link to={`/transfers/${x.id}`} className="inline-flex min-h-11 items-center font-medium text-primary underline">{t('transfers.one', { number: x.number })}</Link>
                  <span className="text-sm text-text-muted wrap-break-word">{t('transfers.route', { from: x.from_branch, to: x.to_branch })}</span>
                </span>
                <Chip tone={TRANSFER_TONE[x.status]}>{t(`transfers.status.${x.status}`)}</Chip>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </main>
  );
}
