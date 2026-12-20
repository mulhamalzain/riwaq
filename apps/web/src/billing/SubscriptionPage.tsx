import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../lib/api';
import { useSession } from '../lib/session';

const BRANDS = ['mada', 'visa', 'mastercard', 'apple_pay'] as const;
const CYCLES = ['monthly', 'annual'] as const;

interface SubData {
  plan_key: string;
  cycle: 'monthly' | 'annual';
  branches_count: number;
  status: string;
  payment_method_label: string;
  grace_until: string | null;
  current_period_end: string;
}

interface InvoiceRow {
  id: string;
  invoice_number: string;
  gross_halalas: number;
  vat_halalas: number;
  issued_at: string;
}

interface PlanRow {
  key: string;
  name: string;
  monthly_halalas: number;
  annual_halalas: number;
  extra_branch_halalas: number;
}

export function SubscriptionPage() {
  const { t } = useTranslation();
  const token = useSession((s) => s.accessToken);
  const [sub, setSub] = useState<SubData | null>(null);
  const [invoices, setInvoices] = useState<InvoiceRow[]>([]);
  const [plans, setPlans] = useState<PlanRow[]>([]);
  const [brand, setBrand] = useState<(typeof BRANDS)[number]>('mada');
  const [last4, setLast4] = useState('4242');
  const [planKey, setPlanKey] = useState('start');
  const [cycle, setCycle] = useState<'monthly' | 'annual'>('monthly');
  const [branches, setBranches] = useState(1);
  const [prorationDelta, setProrationDelta] = useState<number | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let active = true;
    const headers: HeadersInit = token ? { Authorization: `Bearer ${token}` } : {};
    Promise.all([
      fetch('/api/v1/billing/subscription', { headers }).then((r) => (r.ok ? r.json() : null)),
      fetch('/api/v1/public/plans').then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([subRes, plansRes]) => {
        if (!active) return;
        const sData = subRes as { subscription?: SubData; invoices?: InvoiceRow[] } | null;
        if (sData?.subscription) {
          setSub(sData.subscription);
          setPlanKey(sData.subscription.plan_key);
          setCycle(sData.subscription.cycle);
          setBranches(sData.subscription.branches_count);
          setInvoices(sData.invoices ?? []);
        }
        const pData = plansRes as { items?: PlanRow[] } | null;
        if (pData?.items) setPlans(pData.items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [token, tick]);

  async function saveMethod() {
    await api('/api/v1/billing/payment-method', {
      method: 'POST',
      body: { brand, last4, payment_token: `tok_${brand}_${last4}` },
    });
    setTick((n) => n + 1);
  }

  async function payNow() {
    await api('/api/v1/billing/pay', {
      method: 'POST',
      body: { plan_key: planKey, cycle, branches_count: branches },
    });
    setTick((n) => n + 1);
  }

  async function previewProration() {
    const res = await api<{ delta_halalas: number }>(
      `/api/v1/billing/proration-preview?plan_key=${planKey}&cycle=${cycle}&branches_count=${branches}`,
    );
    setProrationDelta(res.delta_halalas);
  }

  async function applyPlanChange() {
    await api('/api/v1/billing/change-plan', {
      method: 'POST',
      body: { plan_key: planKey, cycle, branches_count: branches },
    });
    setProrationDelta(null);
    setTick((n) => n + 1);
  }

  async function cancelSub() {
    await api('/api/v1/billing/cancel', {
      method: 'POST',
      body: { reason: cancelReason },
    });
    setCancelReason('');
    setTick((n) => n + 1);
  }

  async function downloadPdf(inv: InvoiceRow) {
    const res = await fetch(`/api/v1/billing/invoices/${inv.id}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${inv.invoice_number}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <h1 className="font-display text-2xl font-semibold text-text">{t('billing.title')}</h1>

      {sub?.status === 'past_due' ? (
        <p role="alert" className="rounded-card border border-warning/40 bg-surface p-4 text-sm text-warning">
          {t('billing.graceAlert')}
        </p>
      ) : null}

      {sub?.status === 'read_only' ? (
        <p role="alert" className="rounded-card border border-danger/40 bg-surface p-4 text-sm text-danger">
          {t('billing.readOnlyAlert')}
        </p>
      ) : null}

      <section className="rounded-card border border-border bg-surface p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-semibold text-text">{t('billing.planTitle')}</h2>
          {sub ? (
            <span className="rounded-full bg-primary-tint px-3 py-1 text-xs font-semibold text-primary">
              {t(`billing.statuses.${sub.status}`)}
            </span>
          ) : null}
        </div>

        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label htmlFor="sub-plan" className="block text-xs text-text-muted">
              {t('billing.planTitle')}
            </label>
            <select
              id="sub-plan"
              value={planKey}
              onChange={(e) => setPlanKey(e.target.value)}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {plans.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="sub-cycle" className="block text-xs text-text-muted">
              {t('billing.monthly')} / {t('billing.annual')}
            </label>
            <select
              id="sub-cycle"
              value={cycle}
              onChange={(e) => setCycle(e.target.value as 'monthly' | 'annual')}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {CYCLES.map((c) => (
                <option key={c} value={c}>
                  {t(`billing.${c}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="sub-branches" className="block text-xs text-text-muted">
              {t('billing.branchesLabel')}
            </label>
            <input
              id="sub-branches"
              type="number"
              min={1}
              max={100}
              value={branches}
              onChange={(e) => setBranches(Math.max(1, Number(e.target.value) || 1))}
              className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void payNow()}
            className="min-h-11 rounded-button bg-primary px-5 text-sm font-semibold text-on-primary"
          >
            {t('billing.payNow')}
          </button>
          <button
            type="button"
            onClick={() => void previewProration()}
            className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text"
          >
            {t('billing.prorationPreview')}
          </button>
          {prorationDelta !== null ? (
            <button
              type="button"
              onClick={() => void applyPlanChange()}
              className="min-h-11 rounded-button bg-surface-2 px-4 text-sm font-semibold text-primary"
            >
              {t('billing.applyPlanChange')} ({(prorationDelta / 100).toFixed(2)} {t('billing.currency')})
            </button>
          ) : null}
        </div>
      </section>

      <section className="rounded-card border border-border bg-surface p-6 space-y-4">
        <h2 className="text-lg font-semibold text-text">{t('billing.paymentMethodTitle')}</h2>
        <p className="text-sm text-text-muted">
          {sub?.payment_method_label || t('billing.noMethod')}
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="pm-brand" className="block text-xs text-text-muted">
              {t('billing.paymentMethodTitle')}
            </label>
            <select
              id="pm-brand"
              value={brand}
              onChange={(e) => setBrand(e.target.value as (typeof BRANDS)[number])}
              className="mt-1 min-h-11 rounded-input border border-border-input bg-surface px-3 text-sm text-text"
            >
              {BRANDS.map((b) => (
                <option key={b} value={b}>
                  {t(`billing.brands.${b}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="pm-last4" className="block text-xs text-text-muted">
              {t('billing.last4Label')}
            </label>
            <input
              id="pm-last4"
              type="text"
              maxLength={4}
              value={last4}
              onChange={(e) => setLast4(e.target.value)}
              className="mt-1 min-h-11 w-28 rounded-input border border-border-input bg-surface px-3 text-sm text-text tabular-nums"
            />
          </div>
          <button
            type="button"
            onClick={() => void saveMethod()}
            className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text"
          >
            {t('billing.saveMethod')}
          </button>
        </div>
      </section>

      <section className="rounded-card border border-border bg-surface p-6 space-y-4">
        <h2 className="text-lg font-semibold text-text">{t('billing.invoicesTitle')}</h2>
        {invoices.length === 0 ? (
          <p className="text-sm text-text-muted">{t('billing.noInvoices')}</p>
        ) : (
          <ul className="space-y-2">
            {invoices.map((inv) => (
              <li
                key={inv.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-border bg-surface-2 p-4"
              >
                <div>
                  <p className="font-semibold text-text tabular-nums">{inv.invoice_number}</p>
                  <p className="text-xs text-text-muted tabular-nums">
                    {(inv.gross_halalas / 100).toFixed(2)} {t('billing.currency')}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void downloadPdf(inv)}
                  className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-text"
                >
                  {t('billing.downloadPdf')}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="rounded-card border border-border bg-surface p-6 space-y-4">
        <h2 className="text-lg font-semibold text-text">{t('billing.cancelTitle')}</h2>
        <div>
          <label htmlFor="cancel-reason" className="block text-xs text-text-muted">
            {t('billing.cancelReasonLabel')}
          </label>
          <input
            id="cancel-reason"
            type="text"
            value={cancelReason}
            onChange={(e) => setCancelReason(e.target.value)}
            className="mt-1 min-h-11 w-full rounded-input border border-border-input bg-surface px-3 text-sm text-text"
          />
        </div>
        <button
          type="button"
          onClick={() => void cancelSub()}
          className="min-h-11 rounded-button border border-border-input bg-surface px-4 text-sm font-medium text-danger"
        >
          {t('billing.cancelBtn')}
        </button>
      </section>
    </div>
  );
}
