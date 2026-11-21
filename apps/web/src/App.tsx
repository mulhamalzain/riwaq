import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { BRAND } from '@riwaq/brand';

/** «/» until the marketing site (M15): the name, one line, and the two ways in. */
export function App() {
  const { t } = useTranslation();

  useEffect(() => {
    document.documentElement.lang = 'ar';
    document.documentElement.dir = 'rtl';
  }, []);

  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col justify-center gap-6 bg-bg px-4 py-12 text-text">
      <h1 className="font-display text-4xl font-semibold text-primary">{BRAND.nameAr}</h1>
      <p className="text-xl">{t('app.tagline')}</p>
      <div className="flex flex-wrap gap-3">
        <Link to="/login" className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 font-medium text-on-primary hover:bg-primary-pressed">
          {t('app.start')}
        </Link>
        <Link to="/login" className="inline-flex min-h-11 items-center rounded-button border border-border-input bg-surface px-4 font-medium text-text hover:bg-surface-2">
          {t('app.login')}
        </Link>
      </div>
    </main>
  );
}
