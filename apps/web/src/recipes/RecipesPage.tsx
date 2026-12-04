import { Button, Card, Dialog, EmptyState, Money, ShelfIllustration, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { ApiError, api } from '../lib/api';
import { formatQty, parseQty } from '../stock/qty';
import { useProduction, useRecipes, type Batch, type RecipeSummary } from './api';

/** M11.5: produce a batch of a product made ahead (its recipe is «يُحضَّر دفعات»). */
function Produce({ item, byWeight, onDone }: { item: RecipeSummary; byWeight: boolean; onDone: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [qty, setQty] = useState('');
  const [error, setError] = useState<string>();

  async function produce(): Promise<boolean> {
    const amount = parseQty(qty, byWeight);
    if (amount === null) {
      setError(t(byWeight ? 'stock.qtyWeightError' : 'stock.qtyError'));
      return false;
    }
    try {
      const made = await api<Batch>('/production', { method: 'POST', body: { product_id: item.product_id, qty_milli: amount } });
      await onDone(t('recipes.produced', { number: made.number }));
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (next) { setQty(''); setError(undefined); } setOpen(next); }}
      trigger={<Button variant="secondary" aria-label={t('recipes.produce', { name: item.name })}>{t('recipes.produceShort')}</Button>}
      title={t('recipes.produce', { name: item.name })} description={t('recipes.produceHint')}
      confirmLabel={t('recipes.produceConfirm')} cancelLabel={t('stock.cancel')} onConfirm={produce}>
      <TextField label={t('recipes.producedQty')} inputMode="decimal" dir="ltr" value={qty} error={error}
        onChange={(e) => { setQty(e.target.value); setError(undefined); }} />
    </Dialog>
  );
}

function ProductionLog() {
  const { t } = useTranslation();
  const batches = useProduction();
  const items = batches.data?.items ?? [];
  if (items.length === 0) return null;
  return (
    <section aria-label={t('recipes.batches')}>
      <Card className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-text">{t('recipes.batches')}</h2>
        <ul className="flex flex-col divide-y divide-border">
          {items.map((b) => (
            <li key={b.id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
              <span className="font-medium text-text wrap-break-word">{t('recipes.batchLine', { number: b.number, name: b.name })}</span>
              <span className="flex flex-wrap items-baseline gap-3 text-sm tabular-nums text-text">
                <span>{t(b.by_weight ? 'stock.qtyLineKilos' : 'stock.qtyLine', { qty: formatQty(b.qty_milli, b.by_weight) })}</span>
                {b.cost === null ? <span className="text-text-muted">{t('stock.waste.noCost')}</span> : <Money halalas={b.cost} />}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}

/** M11.4 (PRD 13.5 «الوصفات»): every dish with what it costs to make. */
export function RecipesPage() {
  const { t } = useTranslation();
  const recipes = useRecipes();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const items = recipes.data?.items ?? [];
  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="text-2xl text-text">{t('recipes.title')}</h1>
      <p className="text-sm text-text-muted">{t('recipes.hint')}</p>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {recipes.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-16" /><Skeleton className="h-16" /></div>
      ) : recipes.isError ? (
        <p role="status" className="text-text">{recipes.error.message}</p>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState illustration={<ShelfIllustration />} text={t('recipes.empty')}
            actionLabel={t('stock.addProduct')} onAction={() => void navigate('/app/products/new')} />
        </Card>
      ) : (
        <Card>
          <ul className="flex flex-col divide-y divide-border">
            {items.map((r) => (
              <li key={r.product_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2">
                <Link to={`/recipes/${r.product_id}`} aria-label={t('recipes.of', { name: r.name })}
                  className="inline-flex min-h-11 items-center font-medium text-primary underline wrap-break-word">{r.name}</Link>
                <span className="flex flex-wrap items-baseline gap-x-3 text-sm text-text-muted">
                  {r.lines === 0 ? t('recipes.none') : r.cost === null ? t('stock.waste.noCost') : (
                    <span className="flex items-baseline gap-1">{t('recipes.cost')} <Money halalas={r.cost} className="text-text" /></span>
                  )}
                  <span className="flex items-baseline gap-1">{t('recipes.price')} <Money halalas={r.price} className="text-text" /></span>
                  {r.batch ? (
                    <Produce item={r} byWeight={false}
                      onDone={async (message) => { await client.invalidateQueries({ queryKey: ['recipes'] }); await client.invalidateQueries({ queryKey: ['stock'] }); setNotice(message); }} />
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <ProductionLog />
    </main>
  );
}
