import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { MarketingLayout } from './MarketingLayout';

interface HelpArticle {
  topic: string;
  title: string;
  summary: string;
}

const TOPICS = ['all', 'pos', 'zatca', 'stock', 'storefront', 'designer', 'account'] as const;

export function HelpPage() {
  const { t } = useTranslation();
  const [query, setQuery] = useState('');
  const [topic, setTopic] = useState<(typeof TOPICS)[number]>('all');

  const articles = t('helpCenter.articles', { returnObjects: true }) as HelpArticle[];

  const filtered = useMemo(() => {
    const list = Array.isArray(articles) ? articles : [];
    const q = query.trim();
    return list.filter((item) => {
      if (topic !== 'all' && item.topic !== topic) return false;
      if (!q) return true;
      return item.title.includes(q) || item.summary.includes(q);
    });
  }, [articles, query, topic]);

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-4xl px-4 py-12">
        <h1 className="font-display text-3xl font-semibold text-text">
          {t('helpCenter.title')}
        </h1>
        <p className="mt-3 text-base text-text-muted">{t('helpCenter.subtitle')}</p>

        <div className="mt-8 space-y-4">
          <div>
            <label htmlFor="help-search" className="sr-only">
              {t('helpCenter.searchLabel')}
            </label>
            <input
              id="help-search"
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('helpCenter.searchPlaceholder')}
              className="min-h-11 w-full rounded-input border border-border-input bg-surface px-4 text-sm text-text"
            />
          </div>

          <div className="flex flex-wrap gap-2">
            {TOPICS.map((key) => {
              const selected = topic === key;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setTopic(key)}
                  className={
                    selected
                      ? 'min-h-11 rounded-button bg-primary px-4 text-sm font-semibold text-on-primary'
                      : 'min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text hover:bg-surface-2'
                  }
                >
                  {key === 'all' ? t('helpCenter.allTopics') : t(`helpCenter.topics.${key}`)}
                </button>
              );
            })}
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="mt-8 rounded-card border border-border bg-surface p-8 text-center">
            <p className="text-sm text-text-muted">{t('helpCenter.empty')}</p>
            <Link
              to="/contact"
              className="mt-4 inline-flex min-h-11 items-center rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
            >
              {t('helpCenter.contactLink')}
            </Link>
          </div>
        ) : (
          <div className="mt-8 grid gap-4 md:grid-cols-2">
            {filtered.map((article) => (
              <article
                key={article.title}
                className="rounded-card border border-border bg-surface p-6"
              >
                <span className="inline-block rounded-full bg-primary-tint px-3 py-1 text-xs font-medium text-primary">
                  {t(`helpCenter.topics.${article.topic}`)}
                </span>
                <h2 className="mt-3 text-lg font-semibold text-text">{article.title}</h2>
                <p className="mt-2 text-sm leading-relaxed text-text-muted">{article.summary}</p>
              </article>
            ))}
          </div>
        )}
      </section>
    </MarketingLayout>
  );
}
