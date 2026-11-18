import { Card, EmptyState, ReceiptIllustration } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AppShell } from '../renderer/AppShell';
import { ZatcaCard } from './ZatcaCard';

/** Home. Real metrics arrive with sales (M4) and reports (M14); no placeholder numbers. */
export function HomePage() {
  const { t } = useTranslation();
  const me = useSession((s) => s.me);
  if (!me) return null;
  return (
    <AppShell>
      <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl text-text">{t('home.welcome', { name: me.tenant.name })}</h1>
          <p className="text-text-muted">{t('home.role', { role: me.role.name })}</p>
        </div>
        <ZatcaCard />
        <Card>
          <EmptyState illustration={<ReceiptIllustration />} text={t('home.empty')} />
        </Card>
      </main>
    </AppShell>
  );
}
