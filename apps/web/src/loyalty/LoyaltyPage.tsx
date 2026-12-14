import { Button, Card, Money, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useLoyalty, type Program } from './api';
import { Coupons } from './Coupons';
import { OfflineUses } from './OfflineUses';
import { Promotions } from './Promotions';
import { StampCards } from './StampCards';

const whole = (text: string) => (/^\d+$/.test(text.trim()) ? Number(text.trim()) : null);

/** M12.1: the points program: on or off, points per riyal, what a point is worth, expiry. */
function PointsCard({ program }: { program: Program }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [enabled, setEnabled] = useState(program.enabled);
  const [perRiyal, setPerRiyal] = useState(String(program.points_per_riyal));
  const [value, setValue] = useState(String(program.point_value));
  const [expiry, setExpiry] = useState(program.expiry_days ? String(program.expiry_days) : '');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const pointValue = whole(value);

  async function save() {
    const ppr = whole(perRiyal);
    const days = expiry.trim() === '' ? null : whole(expiry);
    if (ppr === null || ppr < 1 || ppr > 1000) return setError(t('loyalty.perRiyalError'));
    if (pointValue === null || pointValue < 1 || pointValue > 10000) return setError(t('loyalty.valueError'));
    if (expiry.trim() !== '' && (days === null || days < 1 || days > 3650)) return setError(t('loyalty.expiryError'));
    setBusy(true);
    setError('');
    try {
      await api('/loyalty', {
        method: 'PUT',
        body: { enabled, points_per_riyal: ppr, point_value: pointValue, expiry_days: days },
      });
      await client.invalidateQueries({ queryKey: ['loyalty'] });
      setNotice(t(enabled ? 'loyalty.savedOn' : 'loyalty.savedOff'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-col gap-3">
      <h2 className="text-lg font-semibold text-text">{t('loyalty.points.title')}</h2>
      <p className="text-sm text-text-muted">{t('loyalty.points.hint')}</p>
      <label className="flex min-h-11 items-center gap-2 text-text">
        <input type="checkbox" checked={enabled} onChange={(e) => { setEnabled(e.target.checked); setNotice(''); }} className="size-5 accent-primary" />
        {t('loyalty.points.enable')}
      </label>
      <div className="grid gap-3 sm:grid-cols-3">
        <TextField label={t('loyalty.points.perRiyal')} inputMode="numeric" dir="ltr" value={perRiyal}
          onChange={(e) => { setPerRiyal(e.target.value); setError(''); setNotice(''); }} />
        <TextField label={t('loyalty.points.value')} inputMode="numeric" dir="ltr" value={value}
          onChange={(e) => { setValue(e.target.value); setError(''); setNotice(''); }} />
        <TextField label={t('loyalty.points.expiry')} inputMode="numeric" dir="ltr" value={expiry}
          placeholder={t('loyalty.points.never')}
          onChange={(e) => { setExpiry(e.target.value); setError(''); setNotice(''); }} />
      </div>
      {pointValue ? (
        <p className="text-sm text-text" aria-live="polite">
          {t('loyalty.points.example')} <Money halalas={pointValue * 100} />
        </p>
      ) : null}
      {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}
      <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
      <div>
        <Button loading={busy} onClick={save}>{t('loyalty.save')}</Button>
      </div>
    </Card>
  );
}

/** M12: «الولاء» — how the shop rewards its regular customers. */
export function LoyaltyPage() {
  const { t } = useTranslation();
  const program = useLoyalty();

  return (
    <main className="flex flex-col gap-4 p-4">
      <h1 className="text-2xl text-text">{t('loyalty.title')}</h1>
      <p className="text-sm text-text-muted">{t('loyalty.hint')}</p>
      {program.isPending ? (
        <div aria-busy="true"><Skeleton className="h-48" /></div>
      ) : program.isError ? (
        <p role="status" className="text-text">{program.error.message}</p>
      ) : (
        <div className="flex flex-col gap-4">
          <PointsCard program={program.data} />
          <StampCards />
          <Promotions />
          <OfflineUses />
          <Coupons />
        </div>
      )}
    </main>
  );
}
