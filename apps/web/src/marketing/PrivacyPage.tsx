import { useTranslation } from 'react-i18next';
import { MarketingLayout } from './MarketingLayout';

interface LegalSection {
  heading: string;
  body: string;
}

export function PrivacyPage() {
  const { t } = useTranslation();
  const sections = t('legal.privacy.sections', { returnObjects: true }) as LegalSection[];

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-3xl px-4 py-12">
        <p className="text-sm text-text-muted">{t('legal.updatedAt')}</p>
        <h1 className="mt-2 font-display text-3xl font-semibold text-text">
          {t('legal.privacy.title')}
        </h1>
        <p className="mt-4 text-base leading-relaxed text-text-muted">
          {t('legal.privacy.intro')}
        </p>

        <div className="mt-8 space-y-6">
          {sections.map((section) => (
            <article
              key={section.heading}
              className="rounded-card border border-border bg-surface p-6"
            >
              <h2 className="text-lg font-semibold text-text">{section.heading}</h2>
              <p className="mt-2 text-sm leading-relaxed text-text-muted">{section.body}</p>
            </article>
          ))}
        </div>
      </section>
    </MarketingLayout>
  );
}
