import { SignOut } from '@phosphor-icons/react';
import { BRAND } from '@riwaq/brand';
import { Button, Card, EmptyState, ReceiptIllustration } from '@riwaq/ui';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { useSession } from '../lib/session';
import { logout } from '../lib/tenant';

/** Home shell. Real metrics arrive with sales (M4) and reports (M14); no placeholder numbers. */
export function HomePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const me = useSession((s) => s.me);
  const [busy, setBusy] = useState(false);
  if (!me) return null;

  async function signOut() {
    setBusy(true);
    try {
      await logout();
    } finally {
      navigate('/login', { replace: true });
    }
  }

  return (
    <div className="min-h-dvh">
      <header className="flex items-center justify-between gap-4 border-b border-border bg-surface px-4 py-3">
        <p className="font-display text-xl text-primary">{BRAND.nameAr}</p>
        <Button variant="ghost" loading={busy} onClick={signOut} icon={<SignOut aria-hidden className="size-5 rtl:-scale-x-100" />}>
          {t('auth.logout')}
        </Button>
      </header>
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl text-text">{t('home.welcome', { name: me.tenant.name })}</h1>
          <p className="text-text-muted">{t('home.role', { role: me.role.name })}</p>
        </div>
        <Card>
          <EmptyState illustration={<ReceiptIllustration />} text={t('home.empty')} />
        </Card>
      </main>
    </div>
  );
}
