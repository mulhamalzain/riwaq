import { Button, Card, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useBranches, useStock } from '../stock/api';
import { parseQty } from '../stock/qty';
import type { Transfer } from './api';

interface Draft {
  key: number;
  product_id: string;
  qty: string;
}

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** M11.7: request a transfer: from which branch, to which, and what. */
export function NewTransferPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const client = useQueryClient();
  const branches = (useBranches().data?.items ?? []).filter((b) => b.active);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const stock = useStock(from);
  const products = stock.data?.items ?? [];
  const [lines, setLines] = useState<Draft[]>([]);
  const [next, setNext] = useState(1);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const byWeight = (id: string) => products.find((p) => p.product_id === id)?.by_weight ?? false;

  function change(key: number, patch: Partial<Draft>) {
    setLines((ls) => ls.map((l) => (l.key === key ? { ...l, ...patch } : l)));
    setError('');
  }

  async function save() {
    if (!from || !to) {
      setError(t('transfers.pickBranches'));
      return;
    }
    const body = [];
    for (const l of lines) {
      const qty = parseQty(l.qty, byWeight(l.product_id));
      if (!l.product_id || qty === null) {
        setError(t('transfers.lineError'));
        return;
      }
      body.push({ product_id: l.product_id, qty_milli: qty });
    }
    if (body.length === 0) {
      setError(t('transfers.lineError'));
      return;
    }
    setBusy(true);
    try {
      const made = await api<Transfer>('/transfers', { method: 'POST', body: { from_branch_id: from, to_branch_id: to, lines: body } });
      await client.invalidateQueries({ queryKey: ['transfers'] });
      void navigate(`/transfers/${made.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  const branchSelect = (label: string, value: string, onChange: (v: string) => void) => (
    <label className="flex min-w-48 flex-1 flex-col gap-1 text-sm text-text">
      {label}
      <select value={value} onChange={(e) => { onChange(e.target.value); setError(''); }} className={SELECT}>
        <option value="">{t('transfers.chooseBranch')}</option>
        {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
      </select>
    </label>
  );

  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/transfers" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('transfers.back')}</Link>
      <h1 className="text-2xl text-text">{t('transfers.new')}</h1>
      <Card className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-3">
          {branchSelect(t('transfers.from'), from, setFrom)}
          {branchSelect(t('transfers.to'), to, setTo)}
        </div>
        {lines.map((l, i) => (
          <div key={l.key} className="grid gap-3 border-t border-border pt-4 sm:grid-cols-[2fr_1fr_auto] sm:items-end">
            <label className="flex flex-col gap-1 text-sm text-text">
              {t('purchases.product', { n: i + 1 })}
              <select value={l.product_id} onChange={(e) => change(l.key, { product_id: e.target.value })} className={SELECT}>
                <option value="">{t('purchases.chooseProduct')}</option>
                {products.map((p) => <option key={p.product_id} value={p.product_id}>{p.name}</option>)}
              </select>
            </label>
            <TextField label={t(byWeight(l.product_id) ? 'purchases.qtyKilos' : 'purchases.qty', { n: i + 1 })} inputMode="decimal" dir="ltr"
              value={l.qty} onChange={(e) => change(l.key, { qty: e.target.value })} />
            <Button variant="secondary" aria-label={t('purchases.removeLine', { n: i + 1 })} onClick={() => setLines(lines.filter((x) => x.key !== l.key))}>
              {t('recipes.remove')}
            </Button>
          </div>
        ))}
        <Button variant="secondary" className="self-start"
          onClick={() => { setLines([...lines, { key: next, product_id: '', qty: '' }]); setNext(next + 1); }}>
          {t('transfers.addLine')}
        </Button>
      </Card>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <Button loading={busy} className="self-start" onClick={() => void save()}>{t('transfers.request')}</Button>
    </main>
  );
}
