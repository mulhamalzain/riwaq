import { Button, Card, Money, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { ApiError, api } from '../lib/api';
import { parseRiyals } from '../renderer/format';
import { useStock } from '../stock/api';
import { parseQty } from '../stock/qty';
import { AddSupplier } from './PurchasesPage';
import { useSuppliers, type PurchaseOrder } from './api';

interface Draft {
  key: number;
  product_id: string;
  qty: string;
  cost: string;
}

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** M11.6: a new purchase order: the supplier, then each product with its quantity and unit cost. */
export function NewPurchasePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const client = useQueryClient();
  const suppliers = useSuppliers();
  const stock = useStock();
  const [supplier, setSupplier] = useState('');
  const [lines, setLines] = useState<Draft[]>([]);
  const [next, setNext] = useState(1);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const products = stock.data?.items ?? [];
  const byWeight = (id: string) => products.find((p) => p.product_id === id)?.by_weight ?? false;

  const amounts = lines.map((l) => ({ qty: parseQty(l.qty, byWeight(l.product_id)), cost: parseRiyals(l.cost) }));
  const total = amounts.reduce((sum, a) => sum + (a.qty !== null && a.cost !== null && a.cost >= 0 ? Math.round((a.qty * a.cost) / 1000) : 0), 0);

  function change(key: number, patch: Partial<Draft>) {
    setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
    setError('');
  }

  async function save() {
    if (!supplier) {
      setError(t('purchases.pickSupplier'));
      return;
    }
    if (lines.length === 0 || lines.some((l, i) => !l.product_id || amounts[i]?.qty == null || amounts[i]?.cost == null || (amounts[i]?.cost ?? -1) < 0)) {
      setError(t('purchases.lineError'));
      return;
    }
    setBusy(true);
    try {
      const order = await api<PurchaseOrder>('/purchases', {
        method: 'POST',
        body: { supplier_id: supplier, lines: lines.map((l, i) => ({ product_id: l.product_id, qty_milli: amounts[i]?.qty, unit_cost: amounts[i]?.cost })) },
      });
      await client.invalidateQueries({ queryKey: ['purchases'] });
      void navigate(`/purchases/${order.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/purchases" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('purchases.back')}</Link>
      <h1 className="text-2xl text-text">{t('purchases.new')}</h1>
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-64 flex-1 flex-col gap-1 text-sm text-text">
            {t('purchases.supplier')}
            <select value={supplier} onChange={(e) => { setSupplier(e.target.value); setError(''); }} className={SELECT}>
              <option value="">{t('purchases.chooseSupplier')}</option>
              {(suppliers.data?.items ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          <AddSupplier onAdded={() => client.invalidateQueries({ queryKey: ['purchases', 'suppliers'] })} />
        </div>
        {lines.map((l, i) => (
          <div key={l.key} className="grid gap-3 border-t border-border pt-4 sm:grid-cols-[2fr_1fr_1fr_auto] sm:items-end">
            <label className="flex flex-col gap-1 text-sm text-text">
              {t('purchases.product', { n: i + 1 })}
              <select value={l.product_id} onChange={(e) => change(l.key, { product_id: e.target.value })} className={SELECT}>
                <option value="">{t('purchases.chooseProduct')}</option>
                {products.map((p) => <option key={p.product_id} value={p.product_id}>{p.name}</option>)}
              </select>
            </label>
            <TextField label={t(byWeight(l.product_id) ? 'purchases.qtyKilos' : 'purchases.qty', { n: i + 1 })} inputMode="decimal" dir="ltr"
              value={l.qty} onChange={(e) => change(l.key, { qty: e.target.value })} />
            <TextField label={t('purchases.unitCost', { n: i + 1 })} inputMode="decimal" dir="ltr"
              value={l.cost} onChange={(e) => change(l.key, { cost: e.target.value })} />
            <Button variant="secondary" aria-label={t('purchases.removeLine', { n: i + 1 })} onClick={() => setLines(lines.filter((x) => x.key !== l.key))}>
              {t('recipes.remove')}
            </Button>
          </div>
        ))}
        <Button variant="secondary" className="self-start"
          onClick={() => { setLines([...lines, { key: next, product_id: '', qty: '', cost: '' }]); setNext(next + 1); }}>
          {t('purchases.addLine')}
        </Button>
      </Card>
      <p className="flex items-baseline gap-2 text-text"><span className="text-text-muted">{t('purchases.total')}</span><Money halalas={total} className="font-semibold" /></p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <Button loading={busy} className="self-start" onClick={() => void save()}>{t('purchases.save')}</Button>
    </main>
  );
}
