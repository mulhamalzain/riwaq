import { Button, Card, Chip, TextField } from '@riwaq/ui';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';

interface Health {
  state: 'ok' | 'not_registered' | 'late' | 'rejected';
  pending: number;
  rejected: number;
  oldest_pending_hours: number | null;
}

/**
 * Home card for e-invoicing (PRD 14.2). Wording follows PRD 2.2: nothing claims ZATCA
 * approval until the official simulation environment has been passed.
 */
export function ZatcaCard() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const canEdit = useSession((s) => s.me?.permissions.includes('settings.edit') ?? false);
  const canReport = useSession((s) => s.me?.permissions.includes('invoices.issue') ?? false);
  const health = useQuery({ queryKey: ['zatca-health'], queryFn: () => api<Health>('/zatca/health') });
  const [vat, setVat] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  if (!health.data) return null;
  const h = health.data;

  async function saveVat() {
    setBusy(true);
    setError(undefined);
    try {
      await api('/tenant', { method: 'PATCH', body: { vat_number: vat.trim() } });
      await client.invalidateQueries({ queryKey: ['zatca-health'] });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    try {
      await api('/zatca/report', { method: 'POST' });
      await client.invalidateQueries({ queryKey: ['zatca-health'] });
    } finally {
      setBusy(false);
    }
  }

  const tone = h.state === 'ok' ? 'success' : 'danger';
  const message =
    h.state === 'ok' ? t('zatca.ok')
    : h.state === 'not_registered' ? t('zatca.notRegistered')
    : h.state === 'late' ? t('zatca.late', { count: h.pending, hours: Math.floor(h.oldest_pending_hours ?? 0) })
    : t('zatca.rejected');

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-lg font-semibold text-text">{t('zatca.title')}</h2>
        {/* Not registered: the sentence below says it once. */}
        {h.state === 'not_registered' ? null : <Chip tone={tone}>{message.split('.')[0]}</Chip>}
      </div>
      <p className="text-text-muted">{message}</p>
      {h.state === 'not_registered' && canEdit ? (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <TextField label={t('zatca.vatNumber')} hint={t('zatca.vatHint')} inputMode="numeric" dir="ltr"
            maxLength={15} value={vat} onChange={(e) => setVat(e.target.value)} error={error} className="flex-1" />
          <Button variant="secondary" loading={busy} onClick={saveVat}>{t('zatca.saveVat')}</Button>
        </div>
      ) : null}
      {(h.state === 'late' || h.pending > 0) && canReport ? (
        <div><Button variant="secondary" loading={busy} onClick={resend}>{t('zatca.resend')}</Button></div>
      ) : null}
    </Card>
  );
}
