import { Button, Card, Chip, Skeleton, type Tone } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { formatPublicPrice } from './format';
import { usePublicStorefront, useTrackOrder, type OnlineOrderStatus } from './api';

const TONE: Record<OnlineOrderStatus, Tone> = {
  new: 'info',
  accepted: 'primary',
  preparing: 'warning',
  ready: 'success',
  completed: 'neutral',
  rejected: 'danger',
};

/** M13.3 (PRD 13.7, 18.2 path 18): guest live order status page without login. */
export function TrackOrderPage() {
  const { t } = useTranslation();
  const { slug = '', orderNumber = '' } = useParams();
  const shopQuery = usePublicStorefront(slug, null);
  const track = useTrackOrder(slug, orderNumber);
  const eastern = shopQuery.data?.shop.eastern_digits ?? false;

  if (track.isLoading) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4" aria-busy="true">
        <Skeleton className="h-40 w-full" />
      </main>
    );
  }

  if (track.isError || !track.data) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
        <Card className="flex flex-col gap-3">
          <h1 className="text-2xl font-semibold text-text">{t('publicMenu.notFoundTitle')}</h1>
          <p className="text-text-muted">{t('views.itemNotFound')}</p>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => void track.refetch()}>{t('views.retry')}</Button>
            <Link to={`/s/${slug}`} className="inline-flex min-h-11 items-center rounded-button border border-border px-4 text-text hover:bg-surface-2">
              {t('trackOrder.backToMenu')}
            </Link>
          </div>
        </Card>
      </main>
    );
  }

  const order = track.data;

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h1 className="text-2xl font-semibold text-text">
            {t('trackOrder.title', { number: order.order_number })}
          </h1>
          <Chip tone={TONE[order.status]}>{t(`trackOrder.status.${order.status}`)}</Chip>
        </div>

        <p className="text-sm text-text-muted">{t('trackOrder.subtitle')}</p>

        {order.prep_minutes && order.status !== 'rejected' && order.status !== 'completed' ? (
          <p role="status" className="text-base font-medium text-primary">
            {t('trackOrder.prepMinutes', { minutes: order.prep_minutes })}
          </p>
        ) : null}

        {order.reject_reason ? (
          <p role="alert" className="text-sm text-danger">
            {t('trackOrder.rejectReason', { reason: order.reject_reason })}
          </p>
        ) : null}

        <div className="flex flex-col gap-2 border-t border-border pt-3">
          <h2 className="text-sm font-medium text-text-muted">{t('trackOrder.items')}</h2>
          <ul className="flex flex-col gap-1 text-sm text-text">
            {order.items.map((item, idx) => (
              <li key={`${item.product_id}-${idx}`} className="flex justify-between gap-2">
                <span className="wrap-break-word">{item.qty} × {item.name}</span>
                <span dir="ltr" className="tabular-nums">
                  {formatPublicPrice(item.gross, eastern)} {t('publicMenu.currency')}
                </span>
              </li>
            ))}
          </ul>
          <div className="flex items-center justify-between border-t border-border pt-2 font-semibold text-text">
            <span>{t('publicMenu.total')}</span>
            <span>
              <span dir="ltr" className="tabular-nums">{formatPublicPrice(order.gross, eastern)}</span>{' '}
              <span>{t('publicMenu.currency')}</span>
            </span>
          </div>
        </div>

        <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
          {t('trackOrder.backToMenu')}
        </Link>
      </Card>
    </main>
  );
}
