import { Button, Card, Money } from '@riwaq/ui';
import { CheckCircle } from '@phosphor-icons/react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { MarketingLayout } from './MarketingLayout';
import { PRICING_CONFIG, computePlanTotalHalalas } from './plansConfig';

interface ApiPlanRow {
  key: 'start' | 'growth';
  monthly_halalas: number;
  annual_halalas: number;
  extra_branch_halalas: number;
}

export function PricingPage() {
  const { t } = useTranslation();
  const [cycle, setCycle] = useState<'monthly' | 'annual'>('monthly');
  const [branches, setBranches] = useState(1);
  const [plans, setPlans] = useState(PRICING_CONFIG.plans);

  useEffect(() => {
    let active = true;
    fetch('/api/v1/public/plans')
      .then(async (res) => (res.ok ? ((await res.json()) as { items?: ApiPlanRow[] }) : null))
      .then((body) => {
        if (!active || !body?.items?.length) return;
        const byKey = new Map(body.items.map((p) => [p.key, p]));
        setPlans((prev) =>
          prev.map((p) => {
            const remote = byKey.get(p.key);
            if (!remote) return p;
            return {
              ...p,
              monthlyHalalas: remote.monthly_halalas,
              annualHalalas: remote.annual_halalas,
              extraBranchMonthlyHalalas: remote.extra_branch_halalas,
            };
          }),
        );
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  return (
    <MarketingLayout>
      <div className="mx-auto flex max-w-5xl flex-col gap-8 px-4 py-12">
        <div className="text-center">
          <h1 className="font-display text-3xl font-semibold text-text md:text-4xl">
            {t('pricing.title')}
          </h1>
          <p className="mt-2 text-base text-text-muted">{t('pricing.vatNote')}</p>
        </div>

        <Card className="border-primary bg-primary-tint p-5 text-center">
          <p className="text-base font-semibold text-primary">
            {t('pricing.trialBanner', { days: PRICING_CONFIG.trialDays })}
          </p>
        </Card>

        {/* Interactive branch & billing cycle calculator */}
        <Card className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm font-medium text-text">{t('pricing.branchesLabel')}</span>
            <Button
              variant="secondary"
              onClick={() => setBranches((b) => Math.max(1, b - 1))}
              aria-label={t('pricing.decreaseBranch')}
            >
              -
            </Button>
            <span className="min-w-8 text-center font-semibold text-text">{branches}</span>
            <Button
              variant="secondary"
              onClick={() => setBranches((b) => Math.min(20, b + 1))}
              aria-label={t('pricing.increaseBranch')}
            >
              +
            </Button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant={cycle === 'monthly' ? 'primary' : 'secondary'}
              onClick={() => setCycle('monthly')}
            >
              {t('pricing.monthly')}
            </Button>
            <Button
              variant={cycle === 'annual' ? 'primary' : 'secondary'}
              onClick={() => setCycle('annual')}
            >
              {t('pricing.annual')}
            </Button>
            {cycle === 'annual' ? (
              <span className="rounded-full bg-primary-tint px-3 py-1 text-xs font-medium text-primary">
                {t('pricing.annualBadge')}
              </span>
            ) : null}
          </div>
        </Card>

        {/* Plan cards */}
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {plans.map((plan) => {
            const total = computePlanTotalHalalas(plan, branches, cycle);
            const items = t(`pricing.plans.${plan.key}.features`, { returnObjects: true }) as string[];
            return (
              <Card key={plan.key} className="flex flex-col justify-between gap-6 p-6">
                <div>
                  <h2 className="font-display text-2xl font-semibold text-text">
                    {t(`pricing.plans.${plan.key}.name`)}
                  </h2>
                  <p className="mt-1 text-sm text-text-muted">
                    {t(`pricing.plans.${plan.key}.desc`)}
                  </p>
                  <div className="mt-4 flex items-baseline gap-2">
                    <span className="font-display text-3xl font-semibold text-primary">
                      <Money halalas={total} />
                    </span>
                    <span className="text-sm text-text-muted">
                      / {cycle === 'annual' ? t('pricing.perYear') : t('pricing.perMonth')}
                    </span>
                  </div>
                  <ul className="mt-5 flex flex-col gap-2 text-sm text-text">
                    {items.map((line, idx) => (
                      <li key={idx} className="flex items-start gap-2">
                        <CheckCircle aria-hidden className="mt-0.5 size-4 shrink-0 text-success" />
                        <span>{line}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <Link
                  to="/login"
                  className="inline-flex min-h-11 items-center justify-center rounded-button bg-primary px-5 text-base font-medium text-on-primary hover:bg-primary-pressed"
                >
                  {t('app.start')}
                </Link>
              </Card>
            );
          })}
        </div>

        {/* Installment adapter note */}
        <Card className="p-5">
          <h3 className="text-base font-semibold text-text">{t('pricing.installmentTitle')}</h3>
          <p className="mt-1 text-sm text-text-muted">{t('pricing.installmentDesc')}</p>
        </Card>
      </div>
    </MarketingLayout>
  );
}
