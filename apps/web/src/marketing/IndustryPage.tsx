import { Card, Money } from '@riwaq/ui';
import { ArrowRight, CheckCircle, Storefront } from '@phosphor-icons/react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';
import businessTypes from '../../../../templates/business_types.json';
import profilesData from '../../../../templates/profiles.json';
import { MarketingLayout } from './MarketingLayout';

interface Profile {
  kind: 'product' | 'service';
  screens?: string[];
  ask?: string[];
  recipes?: boolean;
  tables?: number;
  catalog?: {
    categories?: { key: string; name: string }[];
    products?: { name: string; price: number; category: string }[];
  };
}

export function IndustryPage() {
  const { slug } = useParams();
  const { t } = useTranslation();

  const allTypes = businessTypes.groups.flatMap((g) => g.types);
  const found = allTypes.find((bt) => bt.key === slug);
  const profiles = profilesData.types as Record<string, Profile>;
  const profile = slug ? profiles[slug] : undefined;

  if (!found || !profile) {
    return (
      <MarketingLayout>
        <div className="mx-auto max-w-3xl px-4 py-16">
          <Card className="p-8 text-center">
            <h1 className="text-2xl font-semibold text-text">{t('industry.notFound')}</h1>
            <Link
              to="/#industries"
              className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-button bg-primary px-5 text-sm font-medium text-on-primary"
            >
              <ArrowRight aria-hidden className="size-4" />
              <span>{t('industry.backAll')}</span>
            </Link>
          </Card>
        </div>
      </MarketingLayout>
    );
  }

  const categories = profile.catalog?.categories ?? [];
  const products = profile.catalog?.products ?? [];

  return (
    <MarketingLayout>
      <div className="mx-auto flex max-w-5xl flex-col gap-8 px-4 py-12">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Storefront aria-hidden className="size-9 text-primary" />
            <div>
              <p className="text-sm text-text-muted">
                {profile.kind === 'service' ? t('industry.kindService') : t('industry.kindProduct')}
              </p>
              <h1 className="font-display text-3xl font-semibold text-text">{found.name}</h1>
            </div>
          </div>
          <Link
            to="/login"
            className="inline-flex min-h-11 items-center rounded-button bg-primary px-6 text-base font-medium text-on-primary hover:bg-primary-pressed"
          >
            {t('industry.startWith')}
          </Link>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Card className="p-5">
            <div className="flex items-center gap-2 text-sm font-medium text-text">
              <CheckCircle aria-hidden className="size-5 text-success" />
              <span>{t('industry.readyCatalog')}</span>
            </div>
            <p className="mt-2 text-sm text-text-muted">
              {t('industry.counts', { cats: categories.length, items: products.length })}
            </p>
          </Card>
          {profile.tables ? (
            <Card className="p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-text">
                <CheckCircle aria-hidden className="size-5 text-success" />
                <span>{t('industry.tablesIncluded', { count: profile.tables })}</span>
              </div>
            </Card>
          ) : null}
          {profile.recipes ? (
            <Card className="p-5">
              <div className="flex items-center gap-2 text-sm font-medium text-text">
                <CheckCircle aria-hidden className="size-5 text-success" />
                <span>{t('industry.recipesIncluded')}</span>
              </div>
            </Card>
          ) : null}
        </div>

        {categories.length > 0 ? (
          <Card className="p-5">
            <h2 className="mb-3 text-lg font-semibold text-text">{t('industry.categoriesTitle')}</h2>
            <div className="flex flex-wrap gap-2">
              {categories.map((c) => (
                <span key={c.key} className="rounded-full bg-primary-tint px-3 py-1 text-sm text-primary">
                  {c.name}
                </span>
              ))}
            </div>
          </Card>
        ) : null}

        {products.length > 0 ? (
          <Card className="p-5">
            <h2 className="mb-4 text-lg font-semibold text-text">{t('industry.samplesTitle')}</h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {products.slice(0, 12).map((p, idx) => (
                <div key={idx} className="flex items-center justify-between rounded-field border border-border bg-bg px-3 py-2.5 text-sm">
                  <span className="font-medium text-text wrap-break-word">{p.name}</span>
                  <Money halalas={p.price} />
                </div>
              ))}
            </div>
          </Card>
        ) : null}
      </div>
    </MarketingLayout>
  );
}
