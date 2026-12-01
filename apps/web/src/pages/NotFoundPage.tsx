import { EmptyState, ReceiptIllustration } from '@riwaq/ui';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { loadSavedMe } from '../lib/savedSession';
import { useSession } from '../lib/session';

/** Any address the app does not know: says so and leads back (never a blank page). */
export function NotFoundPage() {
  const { t } = useTranslation();
  const signedIn = useSession((s) => s.me !== null) || loadSavedMe() !== null;
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 bg-bg px-4 text-center text-text">
      <h1 className="text-2xl">{t('notFound.title')}</h1>
      <EmptyState illustration={<ReceiptIllustration />} text={t('notFound.text')} />
      <Link to={signedIn ? '/home' : '/'} className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 font-medium text-on-primary hover:bg-primary-pressed">
        {t('notFound.back')}
      </Link>
    </main>
  );
}
