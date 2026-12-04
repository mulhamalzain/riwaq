import { Button, Card, Chip, Dialog, EmptyState, Money, ReceiptIllustration, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api } from '../lib/api';
import { usePurchases, useSuppliers, type PurchaseStatus } from './api';

export const STATUS_TONE: Record<PurchaseStatus, 'info' | 'warning' | 'success' | 'neutral'> = {
  open: 'info',
  partial: 'warning',
  received: 'success',
  cancelled: 'neutral',
};

/** Add a supplier: name and phone, nothing else needed to start. */
export function AddSupplier({ onAdded }: { onAdded: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [error, setError] = useState<string>();

  async function save(): Promise<boolean> {
    if (!name.trim()) {
      setError(t('purchases.nameError'));
      return false;
    }
    try {
      await api('/suppliers', { method: 'POST', body: { name: name.trim(), phone: phone.trim() || null } });
      await onAdded(t('purchases.supplierAdded', { name: name.trim() }));
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (next) { setName(''); setPhone(''); setError(undefined); } setOpen(next); }}
      trigger={<Button variant="secondary">{t('purchases.addSupplier')}</Button>}
      title={t('purchases.addSupplier')} confirmLabel={t('stock.save')} cancelLabel={t('stock.cancel')} onConfirm={save}>
      <div className="flex flex-col gap-3">
        <TextField label={t('purchases.supplierName')} value={name} maxLength={120} error={error}
          onChange={(e) => { setName(e.target.value); setError(undefined); }} />
        <TextField label={t('purchases.phone')} inputMode="tel" dir="ltr" value={phone} maxLength={20} onChange={(e) => setPhone(e.target.value)} />
      </div>
    </Dialog>
  );
}

/** M11.6 (PRD 13.5): purchase orders and what is owed to each supplier. */
export function PurchasesPage() {
  const { t } = useTranslation();
  const orders = usePurchases();
  const suppliers = useSuppliers();
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const list = orders.data?.items ?? [];

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/stock" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('stock.count.back')}</Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('purchases.title')}</h1>
        <Link to="/purchases/new" className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 font-medium text-on-primary">{t('purchases.new')}</Link>
      </div>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {orders.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : orders.isError ? (
        <p role="status" className="text-text">{orders.error.message}</p>
      ) : list.length === 0 ? (
        <Card><EmptyState illustration={<ReceiptIllustration />} text={t('purchases.empty')} /></Card>
      ) : (
        <Card>
          <ul className="flex flex-col divide-y divide-border">
            {list.map((o) => (
              <li key={o.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
                <span className="flex flex-col">
                  <Link to={`/purchases/${o.id}`} className="inline-flex min-h-11 items-center font-medium text-primary underline">
                    {t('purchases.order', { number: o.number })}
                  </Link>
                  <span className="text-sm text-text-muted wrap-break-word">{o.supplier}</span>
                </span>
                <span className="flex flex-wrap items-center gap-3 text-sm">
                  <Chip tone={STATUS_TONE[o.status]}>{t(`purchases.status.${o.status}`)}</Chip>
                  <span className="flex items-baseline gap-1 text-text-muted">{t('purchases.remaining')} <Money halalas={o.remaining} className="text-text" /></span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <section aria-label={t('purchases.suppliers')}>
        <Card className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-semibold text-text">{t('purchases.suppliers')}</h2>
            <AddSupplier onAdded={async (message) => { await client.invalidateQueries({ queryKey: ['purchases'] }); setNotice(message); }} />
          </div>
          {(suppliers.data?.items ?? []).length === 0 ? (
            <p className="text-sm text-text-muted">{t('purchases.noSuppliers')}</p>
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {(suppliers.data?.items ?? []).map((s) => (
                <li key={s.id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
                  <span className="flex flex-col">
                    <span className="font-medium text-text wrap-break-word">{s.name}</span>
                    {s.phone ? <span dir="ltr" className="self-end text-sm text-text-muted">{s.phone}</span> : null}
                  </span>
                  <span className="flex items-baseline gap-1 text-sm text-text-muted">{t('purchases.owed')} <Money halalas={s.owed} className="text-text" /></span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </section>
    </main>
  );
}
