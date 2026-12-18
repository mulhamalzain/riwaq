import { Button, Card, Chip, Skeleton, TextField } from '@riwaq/ui';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import { CLOCK_STEPS, formatClock } from '../branches/clock';
import { ApiError, api } from '../lib/api';
import { normalizeDigits } from '../lib/digits';
import { DateInput } from '../renderer/DateInput';

interface BookingOptions {
  bookings_enabled: boolean;
  kind: 'table' | 'service';
  slot_minutes: number;
  shop_name: string;
  resources: { key: string; label: string; seats?: number }[];
  services: { id: string; name: string; price: number }[];
}

interface BookingRow {
  id: string;
  code: string;
  kind: 'table' | 'service';
  resource_label: string;
  service_name: string | null;
  starts_at: string;
  duration_minutes: number;
  status: 'confirmed' | 'seated' | 'completed' | 'cancelled' | 'no_show';
}

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

/** M13.5 Part A (PRD 13.7, 13.8): guest online reservation page /s/:slug/book. */
export function BookPage() {
  const { t } = useTranslation();
  const { slug = '' } = useParams();
  const options = useQuery({
    queryKey: ['storefront', 'book-options', slug],
    queryFn: () => api<BookingOptions>(`/public/s/${encodeURIComponent(slug)}/bookings/options`),
    enabled: Boolean(slug),
    retry: false,
  });

  const [resourceKey, setResourceKey] = useState('');
  const [serviceName, setServiceName] = useState('');
  const [partySize, setPartySize] = useState('2');
  const [date, setDate] = useState('');
  const [time, setTime] = useState('18:00');
  const [guestName, setGuestName] = useState('');
  const [guestPhone, setGuestPhone] = useState('');
  const [notes, setNotes] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [booked, setBooked] = useState<BookingRow | null>(null);

  const [lookupCode, setLookupCode] = useState('');
  const [lookupPhone, setLookupPhone] = useState('');
  const [found, setFound] = useState<BookingRow | null>(null);
  const [lookupMsg, setLookupMsg] = useState('');

  if (options.isLoading) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4" aria-busy="true">
        <Skeleton className="h-48 w-full" />
      </main>
    );
  }

  if (options.isError || !options.data) {
    return (
      <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
        <Card className="flex flex-col gap-3">
          <h1 className="text-2xl font-semibold text-text">{t('publicMenu.notFoundTitle')}</h1>
          <Link to={`/s/${slug}`} className="text-sm text-primary underline">{t('payAtTable.backToMenu')}</Link>
        </Card>
      </main>
    );
  }

  const opt = options.data;
  const chosenResource = resourceKey || opt.resources[0]?.key || '';
  const marks = { am: t('branches.am'), pm: t('branches.pm') };

  async function submitBooking() {
    setError('');
    if (!date || !time) {
      setError(t('errors.required'));
      return;
    }
    if (!guestName.trim()) {
      setError(t('publicMenu.nameRequired'));
      return;
    }
    const phone = normalizeDigits(guestPhone);
    if (!/^05\d{8}$/.test(phone)) {
      setError(t('publicMenu.phoneError'));
      return;
    }
    setBusy(true);
    try {
      const res = await api<BookingRow>(`/public/s/${encodeURIComponent(slug)}/bookings`, {
        method: 'POST',
        body: {
          kind: opt.kind,
          resource_key: chosenResource,
          service_name: opt.kind === 'service' ? serviceName || opt.services[0]?.name || null : null,
          party_size: opt.kind === 'table' ? Math.max(1, Number(partySize) || 2) : null,
          starts_at: `${date}T${time}:00+03:00`,
          guest_name: guestName.trim(),
          guest_phone: phone,
          notes: notes.trim(),
        },
      });
      setBooked(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  async function checkBooking() {
    setLookupMsg('');
    const phone = normalizeDigits(lookupPhone);
    if (!lookupCode.trim() || !/^05\d{8}$/.test(phone)) {
      setLookupMsg(t('publicMenu.phoneError'));
      return;
    }
    try {
      const row = await api<BookingRow>(
        `/public/s/${encodeURIComponent(slug)}/bookings/${encodeURIComponent(lookupCode.trim())}?phone=${encodeURIComponent(phone)}`,
      );
      setFound(row);
    } catch (err) {
      setFound(null);
      setLookupMsg(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  async function cancelFound() {
    if (!found) return;
    const phone = normalizeDigits(lookupPhone);
    try {
      const row = await api<BookingRow>(
        `/public/s/${encodeURIComponent(slug)}/bookings/${encodeURIComponent(found.code)}/cancel`,
        { method: 'POST', body: { phone } },
      );
      setFound(row);
      setLookupMsg(t('bookings.cancelledNotice'));
    } catch (err) {
      setLookupMsg(err instanceof ApiError ? err.message : t('errors.unexpected'));
    }
  }

  return (
    <main className="mx-auto flex max-w-xl flex-col gap-4 p-4">
      <h1 className="text-2xl font-semibold text-text">
        {t('bookings.title', { shop: opt.shop_name })}
      </h1>

      {!opt.bookings_enabled ? (
        <Card className="flex flex-col gap-3">
          <p className="text-text-muted">{t('bookings.disabled')}</p>
          <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
            {t('payAtTable.backToMenu')}
          </Link>
        </Card>
      ) : booked ? (
        <Card className="flex flex-col gap-3">
          <h2 className="text-xl font-semibold text-success">{t('bookings.confirmedTitle')}</h2>
          <p className="text-text">
            {t('bookings.code')}: <strong dir="ltr">{booked.code}</strong>
          </p>
          <p className="text-sm text-text-muted">{booked.resource_label}</p>
          <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
            {t('payAtTable.backToMenu')}
          </Link>
        </Card>
      ) : (
        <Card className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm text-text">
            {t('bookings.resource')}
            <select
              value={chosenResource}
              onChange={(e) => setResourceKey(e.target.value)}
              className={SELECT}
            >
              {opt.resources.map((r) => (
                <option key={r.key} value={r.key}>{r.label}</option>
              ))}
            </select>
          </label>

          {opt.kind === 'service' && opt.services.length > 0 ? (
            <label className="flex flex-col gap-1 text-sm text-text">
              {t('bookings.service')}
              <select
                value={serviceName || opt.services[0]?.name || ''}
                onChange={(e) => setServiceName(e.target.value)}
                className={SELECT}
              >
                {opt.services.map((s) => (
                  <option key={s.id} value={s.name}>{s.name}</option>
                ))}
              </select>
            </label>
          ) : null}

          {opt.kind === 'table' ? (
            <TextField
              label={t('bookings.partySize')}
              inputMode="numeric"
              dir="ltr"
              value={partySize}
              onChange={(e) => setPartySize(e.target.value)}
            />
          ) : null}

          <DateInput
            kind="date"
            label={t('bookings.date')}
            value={date}
            onChange={(v) => { setDate(v ?? ''); setError(''); }}
          />

          <label className="flex flex-col gap-1 text-sm text-text">
            {t('bookings.time')}
            <select value={time} onChange={(e) => setTime(e.target.value)} className={SELECT}>
              {CLOCK_STEPS.map((c) => (
                <option key={c} value={c}>{formatClock(c, marks)}</option>
              ))}
            </select>
          </label>

          <TextField
            label={t('publicMenu.customerName')}
            value={guestName}
            onChange={(e) => { setGuestName(e.target.value); setError(''); }}
          />
          <TextField
            label={t('publicMenu.customerPhone')}
            hint={t('auth.phoneHint')}
            inputMode="tel"
            dir="ltr"
            value={guestPhone}
            onChange={(e) => { setGuestPhone(e.target.value); setError(''); }}
          />
          <TextField
            label={t('bookings.notes')}
            maxLength={240}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />

          {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}

          <Button disabled={busy} onClick={() => void submitBooking()}>
            {t('bookings.confirm')}
          </Button>
        </Card>
      )}

      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold text-text">{t('bookings.lookupTitle')}</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <TextField
            label={t('bookings.lookupCode')}
            dir="ltr"
            value={lookupCode}
            onChange={(e) => setLookupCode(e.target.value)}
          />
          <TextField
            label={t('publicMenu.customerPhone')}
            inputMode="tel"
            dir="ltr"
            value={lookupPhone}
            onChange={(e) => setLookupPhone(e.target.value)}
          />
        </div>
        <Button variant="secondary" onClick={() => void checkBooking()}>{t('bookings.lookupBtn')}</Button>
        {lookupMsg ? <p role="status" className="text-sm text-text">{lookupMsg}</p> : null}
        {found ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2">
            <div className="flex items-center gap-2">
              <span dir="ltr" className="font-semibold text-text">{found.code}</span>
              <Chip tone={found.status === 'confirmed' ? 'success' : 'neutral'}>
                {t(`bookings.status.${found.status}`)}
              </Chip>
            </div>
            {found.status === 'confirmed' ? (
              <Button variant="secondary" onClick={() => void cancelFound()}>{t('bookings.cancelBtn')}</Button>
            ) : null}
          </div>
        ) : null}
      </Card>

      <Link to={`/s/${slug}`} className="text-sm font-medium text-primary underline">
        {t('payAtTable.backToMenu')}
      </Link>
    </main>
  );
}
