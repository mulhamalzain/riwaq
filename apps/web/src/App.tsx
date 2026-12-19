import { Card } from '@riwaq/ui';
import {
  CalendarCheck,
  ChartBar,
  CheckCircle,
  DeviceMobile,
  Gift,
  Package,
  Sliders,
  Sparkle,
  Storefront,
  Wallet,
} from '@phosphor-icons/react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import businessTypes from '../../../templates/business_types.json';
import { MarketingLayout } from './marketing/MarketingLayout';

type PreviewTab = 'pos' | 'menu' | 'reports';

const PREVIEW_TABS: readonly PreviewTab[] = ['pos', 'menu', 'reports'];
const TRUST_KEYS = ['ksa', 'noContract', 'trial', 'anyDevice'] as const;
const STEP_KEYS = ['s1', 's2', 's3'] as const;

export function App() {
  const { t } = useTranslation();
  const [preview, setPreview] = useState<PreviewTab>('pos');

  useEffect(() => {
    document.documentElement.lang = 'ar';
    document.documentElement.dir = 'rtl';
  }, []);

  const features = [
    { key: 'pos', Icon: Wallet },
    { key: 'stock', Icon: Package },
    { key: 'loyalty', Icon: Gift },
    { key: 'storefront', Icon: Storefront },
    { key: 'designer', Icon: Sliders },
    { key: 'ai', Icon: Sparkle },
    { key: 'reports', Icon: ChartBar },
    { key: 'bookings', Icon: CalendarCheck },
  ] as const;

  const faqs = t('landing.faq', { returnObjects: true }) as { q: string; a: string }[];

  return (
    <MarketingLayout>
      {/* Hero with subtle Riwaq arch motif */}
      <section className="relative overflow-hidden border-b border-border bg-bg py-12 md:py-20">
        <svg
          aria-hidden="true"
          viewBox="0 0 800 320"
          className="pointer-events-none absolute inset-x-0 top-0 mx-auto h-72 w-full max-w-5xl opacity-15 text-primary"
          fill="none"
        >
          <path d="M80 320V160a120 120 0 0 1 240 0v160" stroke="currentColor" strokeWidth="2" />
          <path d="M280 320V160a120 120 0 0 1 240 0v160" stroke="currentColor" strokeWidth="2" />
          <path d="M480 320V160a120 120 0 0 1 240 0v160" stroke="currentColor" strokeWidth="2" />
        </svg>

        <div className="relative mx-auto grid max-w-6xl grid-cols-1 items-center gap-10 px-4 lg:grid-cols-2">
          <div className="flex flex-col gap-5">
            <h1 className="font-display text-3xl font-semibold leading-tight text-text md:text-5xl">
              {t('landing.hero.headline')}
            </h1>
            <p className="text-lg text-text-muted">{t('landing.hero.sub')}</p>
            <div className="flex flex-wrap items-center gap-3">
              <Link
                to="/login"
                className="inline-flex min-h-11 items-center rounded-button bg-primary px-6 py-2.5 text-base font-medium text-on-primary hover:bg-primary-pressed"
              >
                {t('landing.hero.cta')}
              </Link>
              <a
                href="#how-it-works"
                className="inline-flex min-h-11 items-center rounded-button border border-border-input bg-surface px-5 py-2.5 text-base font-medium text-text hover:bg-surface-2"
              >
                {t('landing.hero.watch')}
              </a>
            </div>
          </div>

          <Card className="p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-semibold text-text">{t('landing.hero.previewTitle')}</span>
              <div className="flex flex-wrap gap-1.5">
                {PREVIEW_TABS.map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => setPreview(tab)}
                    className={`min-h-11 rounded-button px-3 text-xs font-medium ${
                      preview === tab
                        ? 'bg-primary text-on-primary'
                        : 'bg-surface-2 text-text hover:bg-border'
                    }`}
                  >
                    {t(`landing.hero.previewTabs.${tab}`)}
                  </button>
                ))}
              </div>
            </div>

            {preview === 'pos' ? (
              <div className="flex flex-col gap-3 rounded-card border border-border bg-bg p-4">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-medium text-text">{t('landing.hero.previewPosItem')}</span>
                  <span className="font-semibold text-primary">{t('landing.hero.previewPosTotal')}</span>
                </div>
                <p className="text-xs text-text-muted">{t('landing.hero.previewPosDone')}</p>
              </div>
            ) : preview === 'menu' ? (
              <div className="flex flex-col gap-3 rounded-card border border-border bg-bg p-4">
                <p className="text-sm font-medium text-text">{t('landing.hero.previewMenuLine')}</p>
                <p className="text-xs text-primary">{t('landing.hero.previewMenuStatus')}</p>
              </div>
            ) : (
              <div className="flex flex-col gap-3 rounded-card border border-border bg-bg p-4">
                <p className="text-sm font-medium text-text">{t('landing.hero.previewReportsLine')}</p>
                <p className="text-xs text-primary">{t('landing.hero.previewReportsValue')}</p>
              </div>
            )}
          </Card>
        </div>
      </section>

      {/* Honest trust strip */}
      <section className="border-b border-border bg-surface py-5">
        <div className="mx-auto grid max-w-6xl grid-cols-1 gap-3 px-4 sm:grid-cols-2 lg:grid-cols-4">
          {TRUST_KEYS.map((k) => (
            <div key={k} className="flex items-center gap-2 text-sm text-text">
              <CheckCircle aria-hidden className="size-5 shrink-0 text-success" />
              <span>{t(`landing.trust.${k}`)}</span>
            </div>
          ))}
        </div>
      </section>

      {/* 8 Core features */}
      <section id="features" className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="mb-8 font-display text-2xl font-semibold text-text md:text-3xl">
          {t('landing.featuresTitle')}
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {features.map(({ key, Icon }) => (
            <Card key={key} className="flex flex-col gap-2 p-5">
              <Icon aria-hidden className="size-6 text-primary" />
              <h3 className="text-base font-semibold text-text">{t(`landing.features.${key}.title`)}</h3>
              <p className="text-sm text-text-muted">{t(`landing.features.${key}.desc`)}</p>
            </Card>
          ))}
        </div>
      </section>

      {/* One system instead of many */}
      <section className="border-y border-border bg-surface py-12">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="mb-6 font-display text-2xl font-semibold text-text">{t('landing.oneSystem.title')}</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Card className="bg-surface-2 p-5 text-sm text-text-muted">{t('landing.oneSystem.before')}</Card>
            <Card className="border-primary bg-primary-tint p-5 text-sm font-medium text-primary">{t('landing.oneSystem.after')}</Card>
          </div>
        </div>
      </section>

      {/* How to start + Branded App */}
      <section id="how-it-works" className="mx-auto max-w-6xl px-4 py-14">
        <h2 className="mb-8 font-display text-2xl font-semibold text-text">{t('landing.howTitle')}</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {STEP_KEYS.map((s) => (
            <Card key={s} className="p-5">
              <h3 className="font-semibold text-text">{t(`landing.steps.${s}Title`)}</h3>
              <p className="mt-2 text-sm text-text-muted">{t(`landing.steps.${s}Desc`)}</p>
            </Card>
          ))}
        </div>

        <Card className="mt-8 flex flex-col items-start justify-between gap-4 p-6 md:flex-row md:items-center">
          <div className="flex items-start gap-3">
            <DeviceMobile aria-hidden className="size-7 shrink-0 text-primary" />
            <div>
              <h3 className="text-lg font-semibold text-text">{t('landing.brandedApp.title')}</h3>
              <p className="mt-1 text-sm text-text-muted">{t('landing.brandedApp.desc')}</p>
            </div>
          </div>
          <Link
            to="/pricing"
            className="inline-flex min-h-11 shrink-0 items-center rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-primary hover:bg-surface-2"
          >
            {t('landing.nav.pricing')}
          </Link>
        </Card>
      </section>

      {/* 45+ Business types gallery */}
      <section id="industries" className="border-y border-border bg-surface py-14">
        <div className="mx-auto max-w-6xl px-4">
          <h2 className="font-display text-2xl font-semibold text-text">{t('landing.industriesTitle')}</h2>
          <p className="mt-1 mb-8 text-sm text-text-muted">{t('landing.industriesSub')}</p>
          <div className="flex flex-col gap-6">
            {businessTypes.groups.map((group) => (
              <div key={group.key}>
                <h3 className="mb-3 text-base font-semibold text-text">{group.name}</h3>
                <div className="flex flex-wrap gap-2">
                  {group.types.map((bt) => (
                    <Link
                      key={bt.key}
                      to={`/for/${bt.key}`}
                      className="inline-flex min-h-11 items-center gap-2 rounded-button border border-border bg-bg px-3.5 text-sm text-text hover:border-primary hover:text-primary"
                    >
                      <Storefront aria-hidden className="size-4 shrink-0 text-primary" />
                      <span>{bt.name}</span>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="mx-auto max-w-4xl px-4 py-14">
        <h2 className="mb-6 font-display text-2xl font-semibold text-text">{t('landing.faqTitle')}</h2>
        <div className="flex flex-col gap-3">
          {faqs.map((item, idx) => (
            <details key={idx} className="rounded-card border border-border bg-surface p-4">
              <summary className="cursor-pointer font-medium text-text">{item.q}</summary>
              <p className="mt-2 text-sm text-text-muted">{item.a}</p>
            </details>
          ))}
        </div>
      </section>
    </MarketingLayout>
  );
}
