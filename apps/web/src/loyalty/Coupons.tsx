import { Button, Card, Chip, Dialog, Money, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { DateInput } from '../renderer/DateInput';
import { formatDate, parseRiyals } from '../renderer/format';
import { useCoupons, type CouponRow } from '../gifts/api';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';
const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text.trim()) : null);

/** M12.4: add a code: percent or amount, and the optional minimum, uses and last day. */
function AddCoupon({ onSaved }: { onSaved: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState('');
  const [kind, setKind] = useState<'percent' | 'amount'>('percent');
  const [value, setValue] = useState('');
  const [min, setMin] = useState('');
  const [uses, setUses] = useState('');
  const [lastDay, setLastDay] = useState('');
  const [error, setError] = useState('');

  async function save(): Promise<boolean> {
    const clean = code.trim().toUpperCase();
    if (!/^[A-Z0-9]{3,20}$/.test(clean)) return fail(t('coupons.codeError'));
    const amount = kind === 'percent' ? whole(value) : parseRiyals(value);
    if (kind === 'percent' && (amount === null || amount < 1 || amount > 100)) return fail(t('coupons.percentError'));
    if (kind === 'amount' && (amount === null || amount < 100)) return fail(t('coupons.amountError'));
    const minOrder = min.trim() === '' ? 0 : parseRiyals(min);
    if (minOrder === null || minOrder < 0) return fail(t('coupons.minError'));
    const maxUses = uses.trim() === '' ? null : whole(uses);
    if (uses.trim() !== '' && (maxUses === null || maxUses < 1 || maxUses > 100000)) return fail(t('coupons.usesError'));
    try {
      const made = await api<CouponRow>('/coupons', {
        method: 'POST',
        body: { code: clean, kind, value: amount, min_order: minOrder, max_uses: maxUses, expires_on: lastDay || null },
      });
      await onSaved(t('coupons.added', { code: made.code }));
      return true;
    } catch (err) {
      return fail(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }
  function fail(message: string) {
    setError(message);
    return false;
  }
  const edit = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setError(''); };
  const pick = (set: (v: string) => void) => (v: string | null) => { set(v ?? ''); setError(''); };

  return (
    <Dialog open={open} onOpenChange={(next) => {
      if (next) { setCode(''); setKind('percent'); setValue(''); setMin(''); setUses(''); setLastDay(''); setError(''); }
      setOpen(next);
    }}
      trigger={<Button variant="secondary">{t('coupons.add')}</Button>}
      title={t('coupons.add')} confirmLabel={t('coupons.confirm')} cancelLabel={t('stock.cancel')} onConfirm={save}>
      <div className="flex flex-col gap-3">
        <TextField label={t('coupons.code')} hint={t('coupons.codeHint')} dir="ltr" autoCapitalize="characters" value={code} onChange={edit(setCode)} />
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('coupons.kind')}
          <select value={kind} onChange={(e) => { setKind(e.target.value as typeof kind); setError(''); }} className={SELECT}>
            <option value="percent">{t('coupons.percent')}</option>
            <option value="amount">{t('coupons.amount')}</option>
          </select>
        </label>
        <TextField label={t(kind === 'percent' ? 'coupons.valuePercent' : 'coupons.valueAmount')} inputMode="decimal" dir="ltr" value={value} onChange={edit(setValue)} />
        <TextField label={t('coupons.minOrder')} hint={t('coupons.optional')} inputMode="decimal" dir="ltr" value={min} onChange={edit(setMin)} />
        <TextField label={t('coupons.maxUses')} hint={t('coupons.optional')} inputMode="numeric" dir="ltr" value={uses} onChange={edit(setUses)} />
        <DateInput kind="date" label={t('coupons.lastDay')} hint={t('coupons.optional')} value={lastDay} onChange={pick(setLastDay)} />
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </div>
    </Dialog>
  );
}

function Describe({ c }: { c: CouponRow }) {
  const { t } = useTranslation();
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 text-sm text-text-muted">
      <span className="text-text">
        {c.kind === 'percent' ? t('coupons.offPercent', { value: c.value }) : <>{t('coupons.offAmount')} <Money halalas={c.value} /></>}
      </span>
      {c.min_order > 0 ? <span>{t('coupons.min')} <Money halalas={c.min_order} /></span> : null}
      {c.expires_on ? <span>{t('coupons.until', { date: formatDate(c.expires_on) })}</span> : null}
      <span>
        {t('coupons.uses', { count: c.uses })}
        {c.max_uses !== null ? ` ${t('coupons.limit', { count: c.max_uses })}` : ''}
      </span>
    </span>
  );
}

/** M12.4: «رموز الخصم»: the codes the cashier can type at payment; add, stop or restart. */
export function Coupons() {
  const { t } = useTranslation();
  const coupons = useCoupons();
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const saved = async (message: string) => {
    await client.invalidateQueries({ queryKey: ['coupons'] });
    setNotice(message);
  };
  async function toggle(c: CouponRow) {
    setError('');
    try {
      await api(`/coupons/${c.id}`, { method: 'PATCH', body: { active: !c.active } });
      await saved(t(c.active ? 'coupons.stopped' : 'coupons.started', { code: c.code }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-text">{t('coupons.title')}</h2>
        <AddCoupon onSaved={saved} />
      </div>
      <p className="text-sm text-text-muted">{t('coupons.hint')}</p>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {(coupons.data?.items ?? []).length === 0 ? (
        <p className="text-text">{t('coupons.empty')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {(coupons.data?.items ?? []).map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2">
              <span className="flex flex-col gap-1">
                <span dir="ltr" className="text-end font-semibold text-text wrap-break-word">{c.code}</span>
                <Describe c={c} />
              </span>
              <span className="flex items-center gap-2">
                <Chip tone={c.active ? 'success' : 'neutral'}>{t(c.active ? 'coupons.on' : 'coupons.off')}</Chip>
                <Button variant="ghost" onClick={() => void toggle(c)}>{t(c.active ? 'coupons.stop' : 'coupons.start')}</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
