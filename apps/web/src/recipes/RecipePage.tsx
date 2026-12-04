import { Button, Card, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { ApiError, api } from '../lib/api';
import { parseKilos } from '../pos/weigh';
import { useStock } from '../stock/api';
import { formatQty } from '../stock/qty';
import { WEIGHT_UNITS, useRecipe, type Recipe, type Unit } from './api';

interface Draft {
  key: number;
  ingredient_id: string;
  qty: string;
  unit: Unit;
}

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** M11.4: edit what one dish is made of; the server computes the cost. */
export function RecipePage() {
  const { t } = useTranslation();
  const { productId = '' } = useParams();
  const recipe = useRecipe(productId);
  return (
    <main className="flex flex-col gap-4 p-4">
      <Link to="/recipes" className="inline-flex min-h-11 items-center self-start text-primary underline">{t('recipes.back')}</Link>
      {recipe.isError ? (
        <p role="status" className="text-text">{recipe.error.message}</p>
      ) : recipe.data ? (
        <RecipeEditor key={productId} productId={productId} initial={recipe.data} />
      ) : (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-10" /><Skeleton className="h-40" /></div>
      )}
    </main>
  );
}

function RecipeEditor({ productId, initial }: { productId: string; initial: Recipe }) {
  const { t } = useTranslation();
  const recipe = useRecipe(productId);
  const stock = useStock();
  const client = useQueryClient();
  const [lines, setLines] = useState<Draft[]>(() =>
    initial.lines.map((l, i) => ({ key: -1 - i, ingredient_id: l.ingredient_id, qty: formatQty(l.qty_milli, true).replace(/\.?0+$/, ''), unit: l.unit })),
  );
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [next, setNext] = useState(1);
  const [batch, setBatch] = useState(initial.batch);

  const ingredients = (stock.data?.items ?? []).filter((i) => i.product_id !== productId);
  const weighed = (id: string) => ingredients.find((i) => i.product_id === id)?.by_weight ?? false;
  const unitsFor = (id: string): Unit[] => (weighed(id) ? WEIGHT_UNITS : ['piece']);

  function change(key: number, patch: Partial<Draft>) {
    setLines((ls) => ls.map((l) => {
      if (l.key !== key) return l;
      const merged = { ...l, ...patch };
      if (patch.ingredient_id !== undefined && !unitsFor(merged.ingredient_id).includes(merged.unit)) merged.unit = unitsFor(merged.ingredient_id)[0] ?? 'piece';
      return merged;
    }));
    setError('');
    setNotice('');
  }

  async function save() {
    const body = [];
    for (const l of lines) {
      const qty = parseKilos(l.qty);
      if (!l.ingredient_id || qty === null) {
        setError(t('recipes.lineError'));
        return;
      }
      body.push({ ingredient_id: l.ingredient_id, qty_milli: qty, unit: l.unit });
    }
    setBusy(true);
    setError('');
    try {
      const saved = await api<Recipe>(`/recipes/${productId}`, { method: 'PUT', body: { lines: body, batch } });
      client.setQueryData(['recipes', productId], saved);
      await client.invalidateQueries({ queryKey: ['recipes'], exact: true });
      setNotice(t('recipes.saved'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  const data = recipe.data ?? initial;
  return (
    <>
          <h1 className="text-2xl text-text wrap-break-word">{t('recipes.of', { name: data.name })}</h1>
          <p className="text-sm text-text-muted">{t('recipes.editHint')}</p>
          <Card className="flex flex-col gap-4">
            {lines.length === 0 ? <p className="text-text-muted">{t('recipes.noLines')}</p> : null}
            {lines.map((l, i) => (
              <div key={l.key} className="grid gap-3 border-b border-border pb-4 sm:grid-cols-[2fr_1fr_1fr_auto] sm:items-end">
                <label className="flex flex-col gap-1 text-sm text-text">
                  {t('recipes.ingredient', { n: i + 1 })}
                  <select value={l.ingredient_id} onChange={(e) => change(l.key, { ingredient_id: e.target.value })} className={SELECT}>
                    <option value="">{t('recipes.choose')}</option>
                    {ingredients.map((ing) => <option key={ing.product_id} value={ing.product_id}>{ing.name}</option>)}
                  </select>
                </label>
                <TextField label={t('recipes.qty', { n: i + 1 })} inputMode="decimal" dir="ltr" value={l.qty}
                  onChange={(e) => change(l.key, { qty: e.target.value })} />
                <label className="flex flex-col gap-1 text-sm text-text">
                  {t('recipes.unit', { n: i + 1 })}
                  <select value={l.unit} onChange={(e) => change(l.key, { unit: e.target.value as Unit })} className={SELECT}>
                    {unitsFor(l.ingredient_id).map((u) => <option key={u} value={u}>{t(`recipes.units.${u}`)}</option>)}
                  </select>
                </label>
                <Button variant="secondary" aria-label={t('recipes.removeLine', { n: i + 1 })} onClick={() => setLines(lines.filter((x) => x.key !== l.key))}>{t('recipes.remove')}</Button>
              </div>
            ))}
            <Button variant="secondary" className="self-start"
              onClick={() => { setLines([...lines, { key: next, ingredient_id: '', qty: '', unit: 'piece' }]); setNext(next + 1); }}>
              {t('recipes.add')}
            </Button>
            <label className="flex min-h-11 items-start gap-2 text-text">
              <input type="checkbox" checked={batch} onChange={(e) => { setBatch(e.target.checked); setNotice(''); }} className="mt-1 size-5 shrink-0 accent-primary" />
              <span className="flex flex-col">
                <span>{t('recipes.batch')}</span>
                <span className="text-sm text-text-muted">{t('recipes.batchHint')}</span>
              </span>
            </label>
            {ingredients.length === 0 ? <p className="text-sm text-text-muted">{t('recipes.noIngredients')}</p> : null}
          </Card>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-2 text-text">
            <p className="flex items-baseline gap-2"><span className="text-text-muted">{t('recipes.cost')}</span><Money halalas={data.cost} className="font-semibold" /></p>
            <p className="flex items-baseline gap-2"><span className="text-text-muted">{t('recipes.price')}</span><Money halalas={data.price} /></p>
          </div>
          {data.without_cost > 0 ? <p className="text-sm text-text-muted">{t('recipes.withoutCost')}</p> : null}
          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
          <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
          <Button loading={busy} className="self-start" onClick={() => void save()}>{t('recipes.save')}</Button>
    </>
  );
}
