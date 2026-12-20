import { BRAND } from '@riwaq/brand';
import { type FormEvent, type ReactNode, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router';
import { useSession } from '../lib/session';

interface TwoFaStatus {
  is_platform_admin: boolean;
  totp_enabled: boolean;
  two_fa_verified: boolean;
}

export function AdminLayout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const token = useSession((s) => s.accessToken);
  const setAccessToken = useSession((s) => s.setAccessToken);
  const [status, setStatus] = useState<TwoFaStatus | null>(null);
  const [secret, setSecret] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!token) return;
    let active = true;
    fetch('/api/v1/admin/2fa/status', {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async (res) => (res.ok ? ((await res.json()) as TwoFaStatus) : null))
      .then((data) => {
        if (active && data) setStatus(data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token]);

  async function handleSetup() {
    if (!token) return;
    setError('');
    const res = await fetch('/api/v1/admin/2fa/setup', {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'X-Riwaq-CSRF': '1' },
    });
    if (res.ok) {
      const body = (await res.json()) as { secret: string };
      setSecret(body.secret);
    }
  }

  async function handleVerify(e: FormEvent) {
    e.preventDefault();
    if (!token) return;
    setError('');
    const res = await fetch('/api/v1/admin/2fa/verify', {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({ code }),
    });
    if (!res.ok) {
      setError(t('admin.twoFa.error'));
      return;
    }
    const body = (await res.json()) as { access_token: string };
    setAccessToken(body.access_token);
    setStatus((prev) => (prev ? { ...prev, totp_enabled: true, two_fa_verified: true } : prev));
    setCode('');
  }

  const navItems = [
    { to: '/admin', label: t('admin.nav.overview') },
    { to: '/admin/tenants', label: t('admin.nav.tenants') },
    { to: '/admin/plans', label: t('admin.nav.plans') },
    { to: '/admin/support', label: t('admin.nav.support') },
    { to: '/admin/announcements', label: t('admin.nav.announcements') },
    { to: '/admin/templates', label: t('admin.nav.templates') },
    { to: '/_design', label: t('admin.nav.design') },
  ];

  const needs2Fa = status !== null && !status.two_fa_verified;

  return (
    <div className="min-h-dvh bg-bg text-text">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <Link to="/admin" className="font-display text-xl font-semibold text-primary">
              {BRAND.nameAr}
            </Link>
            <span className="rounded-full bg-primary-tint px-3 py-1 text-xs font-medium text-primary">
              {t('admin.title')}
            </span>
          </div>
          <nav aria-label={t('admin.title')} className="flex flex-wrap items-center gap-2">
            {navItems.map((item) => {
              const active = pathname === item.to;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={
                    active
                      ? 'min-h-11 inline-flex items-center rounded-button bg-primary px-3 text-sm font-semibold text-on-primary'
                      : 'min-h-11 inline-flex items-center rounded-button px-3 text-sm font-medium text-text hover:bg-surface-2'
                  }
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8">
        {needs2Fa ? (
          <section className="mx-auto max-w-md rounded-card border border-border bg-surface p-6">
            <h1 className="font-display text-2xl font-semibold text-text">
              {t('admin.twoFa.title')}
            </h1>
            <p className="mt-2 text-sm text-text-muted">{t('admin.twoFa.subtitle')}</p>

            {!status?.totp_enabled && !secret ? (
              <button
                type="button"
                onClick={() => void handleSetup()}
                className="mt-4 min-h-11 rounded-button border border-border-input bg-surface-2 px-4 text-sm font-medium text-text"
              >
                {t('admin.twoFa.setupBtn')}
              </button>
            ) : null}

            {secret ? (
              <div className="mt-4 rounded-input border border-border bg-surface-2 p-3 text-xs">
                <span className="block text-text-muted">{t('admin.twoFa.secretLabel')}</span>
                <code className="mt-1 block font-mono text-sm font-semibold text-text">{secret}</code>
              </div>
            ) : null}

            <form onSubmit={handleVerify} className="mt-4 space-y-4">
              {error ? (
                <p role="alert" className="text-sm text-danger">
                  {error}
                </p>
              ) : null}
              <div>
                <label htmlFor="admin-totp" className="block text-sm font-medium text-text">
                  {t('admin.twoFa.codeLabel')}
                </label>
                <input
                  id="admin-totp"
                  type="text"
                  inputMode="numeric"
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="mt-1.5 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                />
              </div>
              <button
                type="submit"
                className="min-h-11 w-full rounded-button bg-primary px-4 text-sm font-semibold text-on-primary"
              >
                {t('admin.twoFa.verifyBtn')}
              </button>
            </form>
          </section>
        ) : (
          children
        )}
      </main>
    </div>
  );
}
