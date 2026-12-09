import { Button, Card, Chip, Dialog, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useCatalog } from '../pos/api';
import { useStampCards, type StampCard } from './api';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** M12.2: add a stamp card: a product (or a whole category) and how many stamps fill it. */
function AddCard({ onSaved }: { onSaved: (message: string) => Promise<unknown> }) {
  const { t } = useTranslation();
  const catalog = useCatalog();
  const [open, setOpen] = useState(false);
  const [target, setTarget] = useState('');
  const [needed, setNeeded] = useState('6');
  const [error, setError] = useState('');

  async function save(): Promise<boolean> {
    const n = /^\d+$/.test(needed.trim()) ? Number(needed.trim()) : 0;
    if (!target) {
      setError(t('loyalty.cards.targetError'));
      return false;
    }
    if (n < 2 || n > 50) {
      setError(t('loyalty.cards.neededError'));
      return false;
    }
    const [kind, id] = target.split(':');
    try {
      const card = await api<StampCard>('/loyalty/rewards', {
        method: 'POST',
        body: { [kind === 'c' ? 'category_id' : 'product_id']: id, stamps_needed: n },
      });
      await onSaved(t('loyalty.cards.added', { name: card.name }));
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      return false;
    }
  }

  return (
    <Dialog open={open} onOpenChange={(next) => { if (next) { setTarget(''); setNeeded('6'); setError(''); } setOpen(next); }}
      trigger={<Button variant="secondary">{t('loyalty.cards.add')}</Button>}
      title={t('loyalty.cards.add')} confirmLabel={t('loyalty.cards.confirm')} cancelLabel={t('stock.cancel')} onConfirm={save}>
      <div className="flex flex-col gap-3">
        <label className="flex flex-col gap-1 text-sm text-text">
          {t('loyalty.cards.target')}
          <select value={target} onChange={(e) => { setTarget(e.target.value); setError(''); }} className={SELECT}>
            <option value="">{t('loyalty.cards.pick')}</option>
            {(catalog.data?.categories ?? []).length > 0 ? (
              <optgroup label={t('loyalty.cards.categories')}>
                {(catalog.data?.categories ?? []).map((c) => <option key={c.id} value={`c:${c.id}`}>{c.name}</option>)}
              </optgroup>
            ) : null}
            <optgroup label={t('loyalty.cards.products')}>
              {(catalog.data?.products ?? []).map((p) => <option key={p.id} value={`p:${p.id}`}>{p.name}</option>)}
            </optgroup>
          </select>
        </label>
        <TextField label={t('loyalty.cards.needed')} inputMode="numeric" dir="ltr" value={needed}
          onChange={(e) => { setNeeded(e.target.value); setError(''); }} />
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      </div>
    </Dialog>
  );
}

/** M12.2: the shop's stamp cards («كل 6 أكواب السابع مجانًا»): add, stop or restart. */
export function StampCards() {
  const { t } = useTranslation();
  const cards = useStampCards();
  const client = useQueryClient();
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const saved = async (message: string) => {
    await client.invalidateQueries({ queryKey: ['loyalty'] });
    setNotice(message);
  };
  async function toggle(card: StampCard) {
    setError('');
    try {
      await api(`/loyalty/rewards/${card.id}`, { method: 'PATCH', body: { active: !card.active } });
      await saved(t(card.active ? 'loyalty.cards.stopped' : 'loyalty.cards.started', { name: card.name }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-text">{t('loyalty.cards.title')}</h2>
        <AddCard onSaved={saved} />
      </div>
      <p className="text-sm text-text-muted">{t('loyalty.cards.hint')}</p>
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      {(cards.data?.items ?? []).length === 0 ? (
        <p className="text-text">{t('loyalty.cards.empty')}</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {(cards.data?.items ?? []).map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2">
              <span className="text-text wrap-break-word">{c.name}</span>
              <span className="flex items-center gap-2">
                <Chip tone={c.active ? 'success' : 'neutral'}>{t(c.active ? 'loyalty.cards.on' : 'loyalty.cards.off')}</Chip>
                <Button variant="ghost" onClick={() => void toggle(c)}>{t(c.active ? 'loyalty.cards.stop' : 'loyalty.cards.start')}</Button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
