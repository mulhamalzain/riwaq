import { BRAND } from '@riwaq/brand';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

export function MarketingLayout({ children }: { children: ReactNode }) {
  const { t } = useTranslation();

  return (
    <div className="flex min-h-dvh flex-col bg-bg text-text">
      <header className="sticky top-0 z-30 border-b border-border bg-surface/95 backdrop-blur-xs">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link to="/" className="font-display text-2xl font-semibold text-primary">
            {BRAND.nameAr}
          </Link>

          <nav aria-label={BRAND.nameAr} className="flex flex-wrap items-center gap-4 text-sm font-medium text-text">
            <a href="/#features" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.features')}</a>
            <a href="/#industries" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.industries')}</a>
            <Link to="/pricing" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.pricing')}</Link>
            <a href="/#faq" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.faq')}</a>
            <Link to="/contact" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.contact')}</Link>
          </nav>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/login"
              className="inline-flex min-h-11 items-center rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text hover:bg-surface-2"
            >
              {t('app.login')}
            </Link>
            <Link
              to="/login"
              className="inline-flex min-h-11 items-center rounded-button bg-primary px-4 text-sm font-medium text-on-primary hover:bg-primary-pressed"
            >
              {t('app.start')}
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1">{children}</main>

      <footer className="border-t border-border bg-surface py-10">
        <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 md:flex-row md:items-center md:justify-between">
          <div className="flex flex-wrap items-center gap-4 text-sm text-text-muted">
            <Link to="/pricing" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.pricing')}</Link>
            <Link to="/tools" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.tools')}</Link>
            <Link to="/help" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.help')}</Link>
            <Link to="/status" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.status')}</Link>
            <Link to="/terms" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.terms')}</Link>
            <Link to="/privacy" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.privacy')}</Link>
            <Link to="/contact" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.nav.contact')}</Link>
            <Link to="/login" className="min-h-11 inline-flex items-center hover:text-primary">{t('landing.footer.downloadPos')}</Link>
          </div>
          <p className="text-sm text-text-muted">{t('landing.footer.copyright')}</p>
        </div>
      </footer>
    </div>
  );
}
