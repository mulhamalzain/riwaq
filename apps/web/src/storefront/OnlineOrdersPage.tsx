import { Button, Card, Chip, Dialog, EmptyState, Skeleton, TextField, type Tone } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { formatPublicPrice } from './format';
import { useOnlineOrders, type OnlineOrder, type OnlineOrderStatus } from './api';

const TONE: Record<OnlineOrderStatus, Tone> = {
  new: 'info',
  accepted: 'primary',
  preparing: 'warning',
  ready: 'success',
  completed: 'neutral',
  rejected: 'danger',
};

/** M13.3 (PRD 13.3, 18.2 path 18): merchant incoming online orders — accept, reject, advance. */
export function OnlineOrdersPage() {
  const { t } = useTranslation();
  const query = useOnlineOrders();
  const client = useQueryClient();
  const [prepByOrder, setPrepByOrder] = useState<Record<string, string>>({});
  const [rejecting, setRejecting] = useState<OnlineOrder | null>(null);
  const [reason, setReason] = useState('');
  const [reasonError, setReasonError] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  async function refresh(msg: string) {
    await client.invalidateQueries({ queryKey: ['storefront', 'orders'] });
    setNotice(msg);
  }

  async function accept(order: OnlineOrder) {
    setError('');
    setNotice('');
    setBusyId(order.id);
    const mins = Number(prepByOrder[order.id] ?? '15');
    const prep_minutes = Number.isFinite(mins) && mins >= 1 && mins <= 180 ? Math.round(mins) : 15;
    try {
      await api(`/storefront/orders/${order.id}/accept`, { method: 'POST', body: { prep_minutes } });
      await refresh(t('onlineOrders.acceptedNotice', { number: order.order_number }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusyId(null);
    }
  }

  async function advance(order: OnlineOrder, next: 'preparing' | 'ready' | 'completed') {
    setError('');
    setNotice('');
    setBusyId(order.id);
    try {
      await api(`/storefront/orders/${order.id}/status`, { method: 'POST', body: { status: next } });
      await refresh(t('onlineOrders.updatedNotice', { number: order.order_number }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusyId(null);
    }
  }

  async function confirmReject(): Promise<boolean> {
    if (!rejecting) return false;
    if (!reason.trim()) {
      setReasonError(t('onlineOrders.rejectReasonError'));
      return false;
    }
    setBusyId(rejecting.id);
    try {
      await api(`/storefront/orders/${rejecting.id}/reject`, {
        method: 'POST',
        body: { reason: reason.trim() },
      });
      await refresh(t('onlineOrders.rejectedNotice', { number: rejecting.order_number }));
      setRejecting(null);
      return true;
    } catch (err) {
      setReasonError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    } finally {
      setBusyId(null);
    }
  }

  if (query.isLoading) {
    return (
      <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4" aria-busy="true">
        <h1 className="text-2xl font-semibold text-text">{t('onlineOrders.title')}</h1>
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4">
        <h1 className="text-2xl font-semibold text-text">{t('onlineOrders.title')}</h1>
        <Card className="flex flex-col gap-3">
          <p role="alert" className="text-danger">{t('views.loadError')}</p>
          <div>
            <Button variant="secondary" onClick={() => void query.refetch()}>{t('views.retry')}</Button>
          </div>
        </Card>
      </div>
    );
  }

  const orders = query.data.items;

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold text-text">{t('onlineOrders.title')}</h1>
        <p className="text-sm text-text-muted">{t('onlineOrders.hint')}</p>
      </div>

      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}

      {orders.length === 0 ? (
        <EmptyState text={t('onlineOrders.empty')} />
      ) : (
        <ul className="flex flex-col gap-3">
          {orders.map((order) => (
            <li key={order.id}>
              <Card className="flex flex-col gap-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold text-text">
                      {t('onlineOrders.orderNumber', { number: order.order_number })}
                    </h2>
                    <Chip tone={TONE[order.status]}>{t(`trackOrder.status.${order.status}`)}</Chip>
                  </div>
                  <span className="font-semibold text-primary">
                    <span dir="ltr" className="tabular-nums">{formatPublicPrice(order.gross, false)}</span>{' '}
                    <span>{t('publicMenu.currency')}</span>
                  </span>
                </div>

                <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-text-muted">
                  <span>
                    {order.fulfillment === 'table' && order.table_name
                      ? t('onlineOrders.table', { name: order.table_name })
                      : order.fulfillment === 'delivery'
                        ? `${t('storefrontExtra.delivery')}: ${order.delivery_zone_name ?? ''} — ${order.delivery_address ?? ''}`
                        : order.fulfillment === 'curbside'
                          ? `${t('storefrontExtra.curbside')}: ${order.car_plate ?? ''} (${order.car_color ?? ''})`
                          : t('onlineOrders.pickup')}
                  </span>
                  {order.customer_name ? <span>{order.customer_name}</span> : null}
                  {order.customer_phone ? <span dir="ltr">{order.customer_phone}</span> : null}
                </div>

                <ul className="flex flex-col gap-1 border-t border-border pt-2 text-sm text-text">
                  {order.items.map((item, idx) => (
                    <li key={`${item.product_id}-${idx}`} className="flex flex-wrap justify-between gap-2">
                      <span className="wrap-break-word">
                        {item.qty} × {item.name}
                        {item.note ? <span className="text-text-muted"> ({item.note})</span> : null}
                      </span>
                      <span dir="ltr" className="tabular-nums text-text-muted">
                        {formatPublicPrice(item.gross, false)}
                      </span>
                    </li>
                  ))}
                </ul>

                {order.note ? (
                  <p className="text-sm text-text-muted wrap-break-word">{order.note}</p>
                ) : null}
                {order.reject_reason ? (
                  <p className="text-sm text-danger wrap-break-word">
                    {t('trackOrder.rejectReason', { reason: order.reject_reason })}
                  </p>
                ) : null}

                {order.status === 'new' ? (
                  <div className="flex flex-wrap items-end gap-2 pt-1">
                    <div className="w-36">
                      <TextField
                        label={t('onlineOrders.prepMinutes')}
                        inputMode="numeric"
                        dir="ltr"
                        value={prepByOrder[order.id] ?? '15'}
                        onChange={(e) => setPrepByOrder((p) => ({ ...p, [order.id]: e.target.value }))}
                      />
                    </div>
                    <Button disabled={busyId === order.id} onClick={() => void accept(order)}>
                      {t('onlineOrders.accept')}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={busyId === order.id}
                      onClick={() => {
                        setRejecting(order);
                        setReason('');
                        setReasonError('');
                      }}
                    >
                      {t('onlineOrders.reject')}
                    </Button>
                  </div>
                ) : null}

                {order.status === 'accepted' ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button disabled={busyId === order.id} onClick={() => void advance(order, 'preparing')}>
                      {t('onlineOrders.startPrep')}
                    </Button>
                  </div>
                ) : null}

                {order.status === 'preparing' ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button disabled={busyId === order.id} onClick={() => void advance(order, 'ready')}>
                      {t('onlineOrders.markReady')}
                    </Button>
                  </div>
                ) : null}

                {order.status === 'ready' ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <Button
                      variant="secondary"
                      disabled={busyId === order.id}
                      onClick={() => void advance(order, 'completed')}
                    >
                      {t('onlineOrders.markDone')}
                    </Button>
                  </div>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}

      {rejecting ? (
        <Dialog
          open={Boolean(rejecting)}
          onOpenChange={(open) => { if (!open) setRejecting(null); }}
          title={t('onlineOrders.rejectTitle', { number: rejecting.order_number })}
          confirmLabel={t('onlineOrders.confirmReject')}
          cancelLabel={t('stock.cancel')}
          onConfirm={confirmReject}
        >
          <div className="flex flex-col gap-3">
            <TextField
              label={t('onlineOrders.rejectReason')}
              maxLength={200}
              value={reason}
              onChange={(e) => { setReason(e.target.value); setReasonError(''); }}
            />
            {reasonError ? <p role="alert" className="text-sm text-danger">{reasonError}</p> : null}
          </div>
        </Dialog>
      ) : null}
    </div>
  );
}
