import { Button, Card, Chip, Dialog, Money, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useCatalog } from '../pos/api';
import { DateInput } from '../renderer/DateInput';
import { formatDate, formatDateTime, parseRiyals } from '../renderer/format';
import { usePromotions, type PromotionRow } from './api';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';
const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text.trim()) : null);

/** M12.a: add an automatic promotion: what it takes off, on what, and optionally when. */
function AddPromotion({ onSaved }: { onSaved: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const catalog = useCatalog();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [kind, setKind] = useState<'percent' | 'amount'>('percent');
  const [value, setValue] = useState('');
  // «all», «c:<category id>» or «p:<product id>».
  const [target, setTarget] = useState('all');
  const [firstDay, setFirstDay] = useState('');
  const [lastDay, setLastDay] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [error, setError] = useState('');

  function fail(message: string) {
    setError(message);
    return false;
  }
  async function save(): Promise<boolean> {
    if (!name.trim()) return fail(t('promotions.nameError'));
    const amount = kind === 'percent' ? whole(value) : parseRiyals(value);
    if (kind === 'percent' && (amount === null || amount < 1 || amount > 100)) return fail(t('coupons.percentError'));
    if (kind === 'amount' && (amount === null || amount < 100)) return fail(t('coupons.amountError'));
    if (firstDay && lastDay && firstDay > lastDay) return fail(t('promotions.daysError'));
    if (Boolean(from) !== Boolean(to) || (from && from === to)) return fail(t('promotions.hoursError'));
    try {
      const made = await api<PromotionRow>('/promotions', {
        method: 'POST',
        body: {
          name: name.trim(), kind, value: amount,
          product_id: target.startsWith('p:') ? target.slice(2) : null,
          category_id: target.startsWith('c:') ? target.slice(2) : null,
          starts_on: firstDay || null, ends_on: lastDay || null,
          start_time: from || null, end_time: to || null,
        },
      });
      await onSaved(t('promotions.added', { name: made.name }));
      return true;
    } catch (err) {
      return fail(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }
  const edit = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setError(''); };
  // DateInput gives null while a part is missing: that counts as empty.
  const pick = (set: (v: string) => void) => (v: string | null) => { set(v ?? ''); setError(''); };

  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (next) { setName(''); setKind('percent'); setValue(''); setTarget('all'); setFirstDay(''); setLastDay(''); setFrom(''); setTo(''); setError(''); }
      setOpen(next);
    }}
      trigger={<Button variant="secondary">{t('promotions.add')}</Button>}
      title={t('promotions.add')} confirmLabel={t('coupons.confirm')} cancelLabel={t('stock.cancel')} onConfirm={save}>
      <div className="flex flex-col gap-3">
        <TextField label={t('promotions.name')} hint={t('promotions.nameHint')} maxLength={80} value={name} onChange={edit(setName)} />
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('coupons.kind')}
          <select value={kind} onChange={(e) => { setKind(e.target.value as typeof kind); setError(''); }} className={SELECT}>
            <option value="percent">{t('coupons.percent')}</option>
            <option value="amount">{t('promotions.amount')}</option>
          </select>
        </label>
        <TextField label={t(kind === 'percent' ? 'coupons.valuePercent' : 'promotions.valueAmount')} inputMode="decimal" dir="ltr" value={value} onChange={edit(setValue)} />
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('promotions.target')}
          <select value={target} onChange={edit(setTarget)} className={SELECT}>
            <option value="all">{t('promotions.all')}</option>
            {(catalog.data?.categories ?? []).length > 0 ? (
              <optgroup label={t('promotions.categories')}>
                {catalog.data?.categories.map((c) => <option key={c.id} value={`c:${c.id}`}>{c.name}</option>)}
              </optgroup>
            ) : null}
            <optgroup label={t('promotions.products')}>
              {(catalog.data?.products ?? []).map((p) => <option key={p.id} value={`p:${p.id}`}>{p.name}</option>)}
            </optgroup>
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          {/* M12.10: the Arabic date/time element from M11, not the browser's own fields. */}
          <DateInput kind="date" label={t('promotions.firstDay')} hint={t('coupons.optional')} value={firstDay} onChange={pick(setFirstDay)} />
          <DateInput kind="date" label={t('coupons.lastDay')} hint={t('coupons.optional')} value={lastDay} onChange={pick(setLastDay)} />
          <DateInput kind="time" label={t('promotions.from')} hint={t('coupons.optional')} value={from} onChange={pick(setFrom)} />
          <DateInput kind="time" label={t('promotions.to')} hint={t('coupons.optional')} value={to} onChange={pick(setTo)} />
        </div>
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </div>
    </Dialog>
  );
}

function Describe({ p }: { p: PromotionRow }) {
  const { t } = useTranslation();
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 text-sm text-text-muted">
      <span className="text-text">
        {p.kind === 'percent'
          ? t('coupons.offPercent', { value: p.value })
          : <>{t('coupons.offAmount')} <Money halalas={p.value} /> {t('promotions.perPiece')}</>}
      </span>
      <span className="wrap-break-word">{t('promotions.on', { target: p.target })}</span>
      {p.start_time && p.end_time ? <span dir="ltr" className="tabular">{`${p.start_time} – ${p.end_time}`}</span> : null}
      {p.starts_on ? <span>{t('promotions.since', { date: formatDate(p.starts_on) })}</span> : null}
      {p.ends_on ? <span>{t('coupons.until', { date: formatDate(p.ends_on) })}</span> : null}
      {!p.active && p.stopped_at ? <span>{t('promotions.stoppedAt', { at: formatDateTime(p.stopped_at) })}</span> : null}
      <span>{t('coupons.uses', { count: p.uses })}</span>
    </span>
  );
}

/** M12.a: «العروض التلقائية»: discounts the cashier applies by themselves; add, stop or restart. */
export function Promotions() {
  const { t } = useTranslation();
  const promotions = usePromotions();
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const saved = async (message: string) => {
    await client.invalidateQueries({ queryKey: ['promotions'] });
    setNotice(message);
  };
  async function toggle(p: PromotionRow) {
    setError('');
    try {
      await api(`/promotions/${p.id}`, { method: 'PATCH', body: { active: !p.active } });
      await saved(t(p.active ? 'promotions.stopped' : 'promotions.started', { name: p.name }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }
  const items = promotions.data?.items ?? [];

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-text">{t('promotions.title')}</h2>
        <AddPromotion onSaved={saved} />
      </div>
      <p className="text-sm text-text-muted">{t('promotions.hint')}</p>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {items.length === 0 ? (
        <p className="text-text">{t('promotions.empty')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {items.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2">
              <span className="flex flex-col gap-1">
                <span className="font-semibold text-text wrap-break-word">{p.name}</span>
                <Describe p={p} />
              </span>
              <span className="flex items-center gap-2">
                <Chip tone={p.active ? 'success' : 'neutral'}>{t(p.active ? 'coupons.on' : 'coupons.off')}</Chip>
                <Button variant="ghost" onClick={() => void toggle(p)}>{t(p.active ? 'coupons.stop' : 'coupons.start')}</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
