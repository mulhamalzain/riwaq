import { Button, Card, Chip, Dialog, EmptyState, Money, ShelfIllustration, Skeleton, TextField, formatMoney } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { DateInput } from '../renderer/DateInput';
import { formatDate, parseRiyals } from '../renderer/format';
import { useBranches, useCounts, useRefreshStock, useStock, useWaste, type StockItem } from './api';
import { StartCount } from './StartCount';
import { formatQty, moveBody, parseQty, type Action } from './qty';

const ACTIONS: Action[] = ['receive', 'increase', 'decrease', 'waste'];

/** One dialog per product: a movement (receipt or correction with its reason) and its low level. */
function UpdateStock({ item, branchId, onSaved }: { item: StockItem; branchId: string; onSaved: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState<Action>('receive');
  const [qty, setQty] = useState('');
  const [reason, setReason] = useState('');
  const [level, setLevel] = useState('');
  const [cost, setCost] = useState('');
  const [expires, setExpires] = useState<string | null>(null);
  const [lot, setLot] = useState('');
  const [errors, setErrors] = useState<{ qty?: string; reason?: string; level?: string; cost?: string; form?: string }>({});
  const costText = (halalas: number | null) => (halalas === null ? '' : formatMoney(halalas));
  const levelText = (milli: number | null) => (milli === null ? '' : formatQty(milli, item.by_weight));

  function reset(next: boolean) {
    if (next) {
      setAction('receive');
      setQty('');
      setReason('');
      setLevel(levelText(item.low_stock_milli));
      setCost(costText(item.cost));
      setExpires(null);
      setLot('');
      setErrors({});
    }
    setOpen(next);
  }

  async function save(): Promise<boolean> {
    const found: typeof errors = {};
    const amount = qty.trim() ? parseQty(qty, item.by_weight) : null;
    if (qty.trim() && amount === null) found.qty = t(item.by_weight ? 'stock.qtyWeightError' : 'stock.qtyError');
    if (amount !== null && action !== 'receive' && !reason.trim()) found.reason = t(action === 'waste' ? 'stock.wasteReasonError' : 'stock.reasonError');
    const levelChanged = level.trim() !== levelText(item.low_stock_milli);
    const newLevel = level.trim() ? parseQty(level, item.by_weight) : null;
    if (levelChanged && level.trim() && newLevel === null) found.level = t(item.by_weight ? 'stock.qtyWeightError' : 'stock.qtyError');
    const costChanged = cost.trim() !== costText(item.cost);
    const newCost = cost.trim() ? parseRiyals(cost) : null;
    if (costChanged && cost.trim() && (newCost === null || newCost < 0)) found.cost = t('stock.costError');
    if (amount === null && !qty.trim() && !levelChanged && !costChanged) found.qty = t('stock.nothing');
    setErrors(found);
    if (Object.keys(found).length) return false;
    try {
      // Cost first: a waste recorded in the same save is valued at the new cost.
      if (levelChanged || costChanged) {
        await api(`/stock/${item.product_id}`, {
          method: 'PATCH',
          body: { ...(levelChanged ? { low_stock_milli: newLevel } : {}), ...(costChanged ? { cost: newCost } : {}) },
        });
      }
      if (amount !== null) await api('/stock/moves', { method: 'POST', body: { ...moveBody(item.product_id, action, amount, reason), ...(branchId ? { branch_id: branchId } : {}), ...(action === 'receive' && expires ? { expires_on: expires, lot: lot.trim() || null } : {}) } });
      await onSaved(t('stock.saved', { name: item.name }));
      return true;
    } catch (err) {
      setErrors({ form: err instanceof ApiError ? err.message : t('errors.unexpected') });
      return false;
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={reset}
      trigger={<Button variant="secondary" aria-label={t('stock.update', { name: item.name })}>{t('stock.updateShort')}</Button>}
      title={t('stock.update', { name: item.name })}
      description={t('stock.now', { qty: formatQty(item.qty_milli, item.by_weight) })}
      confirmLabel={t('stock.save')}
      cancelLabel={t('stock.cancel')}
      onConfirm={save}
    >
      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('stock.action')}
          <select value={action} onChange={(e) => setAction(e.target.value as Action)}
            className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
            {ACTIONS.map((a) => <option key={a} value={a}>{t(`stock.actions.${a}`)}</option>)}
          </select>
        </label>
        <TextField label={t(item.by_weight ? 'stock.qtyKilos' : 'stock.qty')} inputMode="decimal" dir="ltr" value={qty} error={errors.qty}
          onChange={(e) => { setQty(e.target.value); setErrors({ ...errors, qty: undefined }); }} />
        {action === 'receive' ? (
          <>
            <DateInput kind="date" label={t('stock.expires')} hint={t('stock.expiresHint')} value={expires ?? ''}
              onChange={(v) => setExpires(typeof v === 'string' ? v : null)} />
            <TextField label={t('stock.lot')} value={lot} maxLength={40} onChange={(e) => setLot(e.target.value)} />
          </>
        ) : null}
        {action !== 'receive' ? (
          <TextField label={t('stock.reason')} value={reason} maxLength={200} error={errors.reason}
            onChange={(e) => { setReason(e.target.value); setErrors({ ...errors, reason: undefined }); }} />
        ) : null}
        <TextField label={t('stock.level')} inputMode="decimal" dir="ltr" value={level} error={errors.level}
          hint={t('stock.levelHint', { qty: formatQty(item.level_milli, item.by_weight) })}
          onChange={(e) => { setLevel(e.target.value); setErrors({ ...errors, level: undefined }); }} />
        <TextField label={t(item.by_weight ? 'stock.costKilo' : 'stock.costPiece')} inputMode="decimal" dir="ltr" value={cost} error={errors.cost}
          hint={t('stock.costHint')}
          onChange={(e) => { setCost(e.target.value); setErrors({ ...errors, cost: undefined }); }} />
        {errors.form ? <p role="alert" className="text-sm text-danger">{errors.form}</p> : null}
      </div>
    </Dialog>
  );
}

/** M11.2: what was thrown away in the last 30 days, with the reason and its value. */
function WasteLog() {
  const { t } = useTranslation();
  const waste = useWaste();
  const data = waste.data;
  if (!data || data.items.length === 0) return null;
  return (
    <section aria-label={t('stock.waste.title')}>
      <Card className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-text">{t('stock.waste.title')}</h2>
          <p className="flex items-baseline gap-2 text-text">
            <span className="text-text-muted">{t('stock.waste.total')}</span>
            <Money halalas={data.total_value} className="font-semibold" />
          </p>
        </div>
        {data.without_cost > 0 ? <p className="text-sm text-text-muted">{t('stock.waste.withoutCost', { count: data.without_cost })}</p> : null}
        <ul className="flex flex-col divide-y divide-border">
          {data.items.map((w) => (
            <li key={w.id} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2">
              <span className="flex flex-col">
                <span className="font-medium text-text wrap-break-word">{w.name}</span>
                <span className="text-sm text-text-muted wrap-break-word">{w.reason}</span>
              </span>
              <span className="flex items-baseline gap-3 tabular-nums text-text">
                <span>{t(w.by_weight ? 'stock.qtyLineKilos' : 'stock.qtyLine', { qty: formatQty(w.qty_milli, w.by_weight) })}</span>
                {w.value === null ? <span className="text-sm text-text-muted">{t('stock.waste.noCost')}</span> : <Money halalas={w.value} />}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}

/** M11.3: counts still waiting (open or sent for approval), so the approver can find them. */
function PendingCounts() {
  const { t } = useTranslation();
  const counts = useCounts();
  const pending = (counts.data?.items ?? []).filter((c) => c.status === 'open' || c.status === 'submitted');
  if (pending.length === 0) return null;
  return (
    <section aria-label={t('stock.count.pending')}>
      <Card className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold text-text">{t('stock.count.pending')}</h2>
        <ul className="flex flex-col">
          {pending.map((c) => (
            <li key={c.id}>
              <Link to={`/stock/counts/${c.id}`} className="inline-flex min-h-11 items-center text-primary underline">
                {t('stock.count.link', { number: c.number, status: t(`stock.count.status.${c.status}`) })}
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </section>
  );
}

/** M11.1 (PRD 13.5): what is in stock, and the one place to receive goods or correct the count. */
export function StockPage() {
  const { t } = useTranslation();
  const [branchId, setBranchId] = useState('');
  const stock = useStock(branchId);
  const branches = useBranches();
  const branchList = (branches.data?.items ?? []).filter((b) => b.active);
  const refresh = useRefreshStock();
  const navigate = useNavigate();
  const canEdit = useSession((s) => s.me?.permissions.includes('inventory.edit') ?? false);
  const canCatalog = useSession((s) => s.me?.permissions.includes('catalog.edit') ?? false);
  const [notice, setNotice] = useState('');
  const items = stock.data?.items ?? [];

  return (
    <main className="flex flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl text-text">{t('stock.title')}</h1>
        <div className="flex flex-wrap items-center gap-3">
          {canEdit ? <Link to="/purchases" className="inline-flex min-h-11 items-center text-primary underline">{t('purchases.link')}</Link> : null}
          <Link to="/stock/reorder" className="inline-flex min-h-11 items-center text-primary underline">{t('reorder.title')}</Link>
          {canCatalog ? <Link to="/products/tools" className="inline-flex min-h-11 items-center text-primary underline">{t('tools.title')}</Link> : null}
          {canEdit && branchList.length > 1 ? <Link to="/transfers" className="inline-flex min-h-11 items-center text-primary underline">{t('transfers.link')}</Link> : null}
          {canEdit && items.length > 0 ? <StartCount items={items} /> : null}
        </div>
      </div>
      <p className="text-sm text-text-muted">{t('stock.hint')}</p>
      {branchList.length > 1 ? (
        <label className="flex max-w-sm flex-col gap-1 text-sm text-text">
          {t('stock.branch')}
          <select value={branchId || branchList[0]?.id} onChange={(e) => setBranchId(e.target.value)}
            className="min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text">
            {branchList.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
        </label>
      ) : null}
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      <PendingCounts />
      {stock.isPending ? (
        <div aria-busy="true" className="flex flex-col gap-3"><Skeleton className="h-20" /><Skeleton className="h-20" /></div>
      ) : stock.isError ? (
        <p role="status" className="text-text">{stock.error.message}</p>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState illustration={<ShelfIllustration />} text={t('stock.empty')}
            actionLabel={t('stock.addProduct')} onAction={() => void navigate('/app/products/new')} />
        </Card>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => (
            <li key={item.product_id}>
              <Card className="flex h-full flex-col gap-3">
                <h2 className="text-lg font-semibold text-text wrap-break-word">{item.name}</h2>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className={`tabular-nums ${item.negative ? 'font-semibold text-danger' : 'text-text'}`}>
                    {t(item.by_weight ? 'stock.qtyLineKilos' : 'stock.qtyLine', { qty: formatQty(item.qty_milli, item.by_weight) })}
                  </p>
                  {item.negative ? <Chip tone="danger">{t('stock.negative')}</Chip> : item.low ? <Chip tone="warning">{t('stock.low')}</Chip> : null}
                </div>
                {item.next_expiry ? <p className="text-sm text-text tabular-nums">{t('stock.nextExpiry', { date: formatDate(item.next_expiry) })}</p> : null}
                {canEdit ? (
                  <UpdateStock item={item} branchId={branchId} onSaved={async (message) => { await refresh(); setNotice(message); }} />
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}
      <WasteLog />
    </main>
  );
}
