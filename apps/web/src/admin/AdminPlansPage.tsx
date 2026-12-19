import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSession } from '../lib/session';
import { AdminLayout } from './AdminLayout';

interface AdminPlan {
  key: string;
  name: string;
  monthly_halalas: number;
  annual_halalas: number;
  extra_branch_halalas: number;
  ai_edits_per_day: number;
  ai_questions_per_day: number;
  max_products: number | null;
  active: boolean;
}

export function AdminPlansPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [plans, setPlans] = useState<AdminPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [savedKey, setSavedKey] = useState('');

  useEffect(() => {
    let active = true;
    fetch('/api/v1/admin/plans', {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
      .then(async (res) => {
        if (!res.ok) throw new Error('plans');
        return (await res.json()) as { items: AdminPlan[] };
      })
      .then((body) => {
        if (!active) return;
        setPlans(body.items ?? []);
        setError(false);
      })
      .catch(() => {
        if (active) setError(true);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  function updateField(key: string, field: keyof AdminPlan, value: number) {
    setPlans((prev) =>
      prev.map((p) => (p.key === key ? { ...p, [field]: value } : p)),
    );
  }

  async function handleSave(plan: AdminPlan) {
    setSavedKey('');
    const res = await fetch(`/api/v1/admin/plans/${plan.key}`, {
      method: 'PATCH',
      headers: {
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        'Content-Type': 'application/json',
        'X-Riwaq-CSRF': '1',
      },
      body: JSON.stringify({
        monthly_halalas: plan.monthly_halalas,
        annual_halalas: plan.annual_halalas,
        extra_branch_halalas: plan.extra_branch_halalas,
        ai_edits_per_day: plan.ai_edits_per_day,
      }),
    });
    if (res.ok) setSavedKey(plan.key);
  }

  return (
    <AdminLayout>
      <section className="space-y-6">
        <div>
          <h1 className="font-display text-2xl font-semibold text-text">
            {t('admin.plans.title')}
          </h1>
          <p className="mt-1 text-sm text-text-muted">{t('admin.plans.subtitle')}</p>
        </div>

        {loading ? (
          <div className="h-32 animate-pulse rounded-card border border-border bg-surface-2 motion-reduce:animate-none" />
        ) : error ? (
          <p role="alert" className="text-sm text-danger">
            {t('admin.plans.error')}
          </p>
        ) : (
          <div className="grid gap-6 md:grid-cols-2">
            {plans.map((plan) => (
              <article
                key={plan.key}
                className="space-y-4 rounded-card border border-border bg-surface p-6"
              >
                <h2 className="font-display text-xl font-semibold text-text">{plan.name}</h2>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor={`m-${plan.key}`}
                      className="block text-xs font-medium text-text-muted"
                    >
                      {t('admin.plans.monthlyHalalas')}
                    </label>
                    <input
                      id={`m-${plan.key}`}
                      type="number"
                      min={0}
                      value={plan.monthly_halalas}
                      onChange={(e) =>
                        updateField(plan.key, 'monthly_halalas', Number(e.target.value) || 0)
                      }
                      className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor={`a-${plan.key}`}
                      className="block text-xs font-medium text-text-muted"
                    >
                      {t('admin.plans.annualHalalas')}
                    </label>
                    <input
                      id={`a-${plan.key}`}
                      type="number"
                      min={0}
                      value={plan.annual_halalas}
                      onChange={(e) =>
                        updateField(plan.key, 'annual_halalas', Number(e.target.value) || 0)
                      }
                      className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor={`eb-${plan.key}`}
                      className="block text-xs font-medium text-text-muted"
                    >
                      {t('admin.plans.extraBranchHalalas')}
                    </label>
                    <input
                      id={`eb-${plan.key}`}
                      type="number"
                      min={0}
                      value={plan.extra_branch_halalas}
                      onChange={(e) =>
                        updateField(plan.key, 'extra_branch_halalas', Number(e.target.value) || 0)
                      }
                      className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor={`ai-${plan.key}`}
                      className="block text-xs font-medium text-text-muted"
                    >
                      {t('admin.plans.aiEdits')}
                    </label>
                    <input
                      id={`ai-${plan.key}`}
                      type="number"
                      min={0}
                      value={plan.ai_edits_per_day}
                      onChange={(e) =>
                        updateField(plan.key, 'ai_edits_per_day', Number(e.target.value) || 0)
                      }
                      className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
                    />
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => void handleSave(plan)}
                    className="min-h-11 rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
                  >
                    {t('admin.plans.save')}
                  </button>
                  {savedKey === plan.key ? (
                    <span className="text-sm text-success">{t('admin.plans.saved')}</span>
                  ) : null}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </AdminLayout>
  );
}
