import { Button, Card, Skeleton, TextField } from '@riwaq/ui';
import { useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { CLOCK_STEPS, formatClock } from '../branches/clock';
import { ApiError, api } from '../lib/api';
import { useSession } from '../lib/session';
import { useStorefrontSettings, type StorefrontSettings } from './api';

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';
const LINK_BUTTON =
  'inline-flex min-h-11 items-center justify-center rounded-button border border-border bg-surface px-4 py-2 text-base font-medium text-text hover:bg-surface-2';

function svgDataUri(svg: string): string {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function SettingsForm({ initial }: { initial: StorefrontSettings }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const canEdit = useSession((s) => (s.me ? s.me.permissions.includes('settings.edit') : true));

  const [slug, setSlug] = useState(initial.slug);
  const [enabled, setEnabled] = useState(initial.enabled);
  const [opens, setOpens] = useState(initial.opens ?? '');
  const [closes, setCloses] = useState(initial.closes ?? '');
  const [cutoff, setCutoff] = useState(String(initial.cutoff_minutes));
  const [easternDigits, setEasternDigits] = useState(initial.eastern_digits);
  const [welcomeNote, setWelcomeNote] = useState(initial.welcome_note);
  const [bookingsEnabled, setBookingsEnabled] = useState(Boolean(initial.bookings_enabled));
  const [bookingSlot, setBookingSlot] = useState(String(initial.booking_slot_minutes ?? 60));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const marks = { am: t('branches.am'), pm: t('branches.pm') };
  const publicPath = `/s/${slug.trim() || initial.slug}`;

  async function save() {
    setError('');
    setNotice('');
    if (Boolean(opens) !== Boolean(closes) || (opens && opens === closes)) {
      setError(t('storefrontSettings.hoursError'));
      return;
    }
    const cutoffNum = /^\d+$/.test(cutoff.trim()) ? Number(cutoff.trim()) : -1;
    if (cutoffNum < 0 || cutoffNum > 180) {
      setError(t('storefrontSettings.cutoffError'));
      return;
    }
    setBusy(true);
    try {
      const updated = await api<StorefrontSettings>('/storefront/settings', {
        method: 'PUT',
        body: {
          slug: slug.trim().toLowerCase(),
          enabled,
          opens: opens || null,
          closes: closes || null,
          cutoff_minutes: cutoffNum,
          eastern_digits: easternDigits,
          welcome_note: welcomeNote.trim(),
          bookings_enabled: bookingsEnabled,
          booking_slot_minutes: Math.min(240, Math.max(15, Number(bookingSlot) || 60)),
        },
      });
      client.setQueryData(['storefront', 'settings'], updated);
      setNotice(t('storefrontSettings.saved'));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setBusy(false);
    }
  }

  async function copyLink() {
    const full = `${window.location.origin}${publicPath}`;
    try {
      await navigator.clipboard?.writeText(full);
      setNotice(t('storefrontSettings.copied'));
    } catch {
      // Clipboard API unavailable in non-secure contexts; ignore silently.
    }
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold text-text">{t('storefrontSettings.title')}</h1>
          <p className="text-sm text-text-muted">{t('storefrontSettings.hint')}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {enabled ? (
            <Link to={publicPath} className={LINK_BUTTON}>{t('storefrontSettings.openPublic')}</Link>
          ) : null}
          <Button variant="secondary" onClick={() => void copyLink()}>{t('storefrontSettings.copyLink')}</Button>
        </div>
      </div>

      <Card className="flex flex-col gap-4">
        <label className="inline-flex min-h-11 items-center gap-3 text-base text-text">
          <input
            type="checkbox"
            checked={enabled}
            disabled={!canEdit}
            onChange={(e) => { setEnabled(e.target.checked); setNotice(''); setError(''); }}
            className="size-5 accent-primary"
          />
          {t('storefrontSettings.enable')}
        </label>

        <TextField
          label={t('storefrontSettings.slug')}
          hint={t('storefrontSettings.slugHint')}
          dir="ltr"
          disabled={!canEdit}
          value={slug}
          onChange={(e) => { setSlug(e.target.value); setNotice(''); setError(''); }}
        />

        <TextField
          label={t('storefrontSettings.welcome')}
          hint={t('storefrontSettings.welcomeHint')}
          maxLength={200}
          disabled={!canEdit}
          value={welcomeNote}
          onChange={(e) => { setWelcomeNote(e.target.value); setNotice(''); setError(''); }}
        />

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1 text-sm text-text">
            {t('storefrontSettings.opens')}
            <select
              value={opens}
              disabled={!canEdit}
              onChange={(e) => { setOpens(e.target.value); setNotice(''); setError(''); }}
              className={SELECT}
            >
              <option value="">{t('branches.noTime')}</option>
              {CLOCK_STEPS.map((c) => <option key={c} value={c}>{formatClock(c, marks)}</option>)}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm text-text">
            {t('storefrontSettings.closes')}
            <select
              value={closes}
              disabled={!canEdit}
              onChange={(e) => { setCloses(e.target.value); setNotice(''); setError(''); }}
              className={SELECT}
            >
              <option value="">{t('branches.noTime')}</option>
              {CLOCK_STEPS.map((c) => <option key={c} value={c}>{formatClock(c, marks)}</option>)}
            </select>
          </label>
        </div>

        <TextField
          label={t('storefrontSettings.cutoff')}
          hint={t('storefrontSettings.cutoffHint')}
          inputMode="numeric"
          dir="ltr"
          disabled={!canEdit}
          value={cutoff}
          onChange={(e) => { setCutoff(e.target.value); setNotice(''); setError(''); }}
        />

        <label className="inline-flex min-h-11 items-center gap-3 text-base text-text">
          <input
            type="checkbox"
            checked={easternDigits}
            disabled={!canEdit}
            onChange={(e) => { setEasternDigits(e.target.checked); setNotice(''); setError(''); }}
            className="size-5 accent-primary"
          />
          {t('storefrontSettings.easternDigits')}
        </label>

        <label className="inline-flex min-h-11 items-center gap-3 text-base text-text">
          <input
            type="checkbox"
            checked={bookingsEnabled}
            disabled={!canEdit}
            onChange={(e) => { setBookingsEnabled(e.target.checked); setNotice(''); setError(''); }}
            className="size-5 accent-primary"
          />
          {t('bookings.enable')}
        </label>

        {bookingsEnabled ? (
          <TextField
            label={t('bookings.slotMinutes')}
            inputMode="numeric"
            dir="ltr"
            disabled={!canEdit}
            value={bookingSlot}
            onChange={(e) => { setBookingSlot(e.target.value); setNotice(''); setError(''); }}
          />
        ) : null}

        <p role="status" className={notice ? 'text-sm text-success' : 'sr-only'}>{notice}</p>
        {error ? <p role="alert" className="text-sm text-danger">{error}</p> : null}

        <div className="flex flex-wrap items-center justify-between gap-3">
          {canEdit ? (
            <Button disabled={busy} onClick={() => void save()}>{t('storefrontSettings.save')}</Button>
          ) : null}
          <Link to="/designer?tab=menu" className="text-sm font-medium text-primary underline">
            {t('storefrontSettings.designerLink')}
          </Link>
        </div>
      </Card>

      <Card className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h2 className="text-lg font-semibold text-text">{t('storefrontSettings.qrTitle')}</h2>
            <p className="text-sm text-text-muted">{t('storefrontSettings.qrHint')}</p>
          </div>
          <Button variant="secondary" onClick={() => window.print()}>{t('storefrontSettings.printQr')}</Button>
        </div>
        <div className="flex items-center gap-4">
          <img
            src={svgDataUri(initial.qr_svg)}
            alt={t('storefrontSettings.qrAlt', { name: t('storefrontSettings.title') })}
            className="size-32 rounded-card border border-border bg-surface p-2"
          />
          <span dir="ltr" className="text-sm text-text-muted wrap-break-word">{publicPath}</span>
        </div>
      </Card>

      {initial.tables.length > 0 ? (
        <Card className="flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <h2 className="text-lg font-semibold text-text">{t('storefrontSettings.tablesQrTitle')}</h2>
            <p className="text-sm text-text-muted">{t('storefrontSettings.tablesQrHint')}</p>
          </div>
          <ul className="grid gap-3 sm:grid-cols-2 md:grid-cols-3">
            {initial.tables.map((tbl) => (
              <li key={tbl.id} className="flex flex-col items-center gap-2 rounded-card border border-border p-3">
                <span className="font-semibold text-text wrap-break-word">{tbl.name}</span>
                <img
                  src={svgDataUri(tbl.qr_svg)}
                  alt={t('storefrontSettings.qrAlt', { name: tbl.name })}
                  className="size-28 rounded-card border border-border bg-surface p-1"
                />
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
    </div>
  );
}

/** M13.1 (PRD 13.7, 13.18): merchant storefront settings, operating hours, Eastern digits toggle,
 * and printable QR codes for the shop and every table. */
export function StorefrontSettingsPage() {
  const { t } = useTranslation();
  const query = useStorefrontSettings();

  if (query.isLoading) {
    return (
      <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4" aria-busy="true">
        <h1 className="text-2xl font-semibold text-text">{t('storefrontSettings.title')}</h1>
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <div className="mx-auto flex max-w-4xl flex-col gap-4 p-4">
        <h1 className="text-2xl font-semibold text-text">{t('storefrontSettings.title')}</h1>
        <Card className="flex flex-col gap-3">
          <p role="alert" className="text-danger">{t('views.loadError')}</p>
          <div>
            <Button variant="secondary" onClick={() => void query.refetch()}>{t('views.retry')}</Button>
          </div>
        </Card>
      </div>
    );
  }

  return <SettingsForm initial={query.data} />;
}
