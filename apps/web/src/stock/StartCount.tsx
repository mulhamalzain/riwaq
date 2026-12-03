import { Button, Dialog } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { ApiError, api } from '../lib/api';
import type { StockCount, StockItem } from './api';

/** M11.3: start a full count, or a count of the products the owner picks. */
export function StartCount({ items }: { items: StockItem[] }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [partial, setPartial] = useState(false);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [error, setError] = useState('');

  async function start(): Promise<boolean> {
    if (partial && chosen.size === 0) {
      setError(t('stock.count.pickOne'));
      return false;
    }
    try {
      const count = await api<StockCount>('/stock/counts', { method: 'POST', body: partial ? { product_ids: [...chosen] } : {} });
      void navigate(`/stock/counts/${count.id}`);
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  const radio = (value: boolean, label: string) => (
    <label className="flex min-h-11 items-center gap-2 text-text">
      <input type="radio" name="count-scope" checked={partial === value} onChange={() => { setPartial(value); setError(''); }} className="size-5 accent-primary" />
      {label}
    </label>
  );

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => { if (next) { setPartial(false); setChosen(new Set()); setError(''); } setOpen(next); }}
      trigger={<Button variant="secondary">{t('stock.count.start')}</Button>}
      title={t('stock.count.start')}
      description={t('stock.count.startHint')}
      confirmLabel={t('stock.count.begin')}
      cancelLabel={t('stock.cancel')}
      onConfirm={start}
    >
      <div className="flex flex-col gap-2">
        <fieldset className="flex flex-col gap-1">
          <legend className="sr-only">{t('stock.count.scope')}</legend>
          {radio(false, t('stock.count.all'))}
          {radio(true, t('stock.count.some'))}
        </fieldset>
        {partial ? (
          <fieldset className="flex max-h-64 flex-col gap-1 overflow-y-auto rounded-field border border-border p-2">
            <legend className="sr-only">{t('stock.count.products')}</legend>
            {items.map((item) => (
              <label key={item.product_id} className="flex min-h-11 items-center gap-2 text-text wrap-break-word">
                <input type="checkbox" className="size-5 shrink-0 accent-primary" checked={chosen.has(item.product_id)}
                  onChange={(e) => {
                    const next = new Set(chosen);
                    if (e.target.checked) next.add(item.product_id); else next.delete(item.product_id);
                    setChosen(next);
                    setError('');
                  }} />
                {item.name}
              </label>
            ))}
          </fieldset>
        ) : null}
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </div>
    </Dialog>
  );
}
