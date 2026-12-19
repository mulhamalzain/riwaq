import { Button, Card, EmptyState, Money, Skeleton } from '@riwaq/ui';
import { ChartBar } from '@phosphor-icons/react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { ApiError, api, apiBlob } from '../lib/api';
import { useSession } from '../lib/session';
import { DateInput } from '../renderer/DateInput';
import { EChart, type ThemeTokens } from './EChart';

type PeriodKey = 'today' | 'yesterday' | 'this_week' | 'this_month' | 'last_month' | 'custom';
type TabKey = 'sales' | 'vat' | 'pnl' | 'expenses';

interface SalesBreakdown {
  orders_count: number;
  gross_halalas: number;
  vat_halalas: number;
  net_ex_vat_halalas: number;
  refunds_halalas: number;
  net_sales_halalas: number;
  avg_invoice_halalas: number;
  discounts_halalas: number;
  series: { bucket: string; orders_count: number; gross_halalas: number }[];
  by_branch: { branch_id: string; name: string; orders_count: number; amount_halalas: number }[];
  by_payment_method: { method: string; label: string; amount_halalas: number }[];
  by_channel: { channel: string; label: string; orders_count: number; amount_halalas: number }[];
  by_category: { name: string; qty_milli: number; amount_halalas: number }[];
  top_products: { name: string; qty_milli: number; gross: number }[];
  by_staff: { name: string; orders_count: number; amount_halalas: number }[];
  label: string;
}

interface VatReport {
  standard_sales_net_halalas: number;
  standard_sales_vat_halalas: number;
  zero_sales_net_halalas: number;
  refunds_net_halalas: number;
  refunds_vat_halalas: number;
  net_output_vat_halalas: number;
  input_vat_halalas: number;
  net_vat_due_halalas: number;
  label: string;
}

interface PnlReport {
  net_sales_ex_vat_halalas: number;
  estimated_cogs_halalas: number;
  cogs_label: string;
  expenses_by_category: { category: string; label: string; amount_halalas: number }[];
  total_expenses_halalas: number;
  estimated_net_profit_halalas: number;
  net_profit_label: string;
  label: string;
}

interface Branch {
  id: string;
  name: string;
}

const SELECT = 'min-h-11 rounded-field border border-border-input bg-surface px-3 text-base text-text';

function sar(halalas: number): number {
  return Number((halalas / 100).toFixed(2));
}

export function ReportsPage() {
  const { t } = useTranslation();
  const me = useSession((s) => s.me);
  const canView = me?.permissions.includes('reports.financial') ?? true;

  const [tab, setTab] = useState<TabKey>('sales');
  const [period, setPeriod] = useState<PeriodKey>('today');
  const [fromDate, setFromDate] = useState<string | null>(null);
  const [toDate, setToDate] = useState<string | null>(null);
  const [branchId, setBranchId] = useState('');

  const [branches, setBranches] = useState<Branch[]>([]);
  const [sales, setSales] = useState<SalesBreakdown | null>(null);
  const [vat, setVat] = useState<VatReport | null>(null);
  const [pnl, setPnl] = useState<PnlReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const buildQuery = useCallback(() => {
    const qs = new URLSearchParams();
    if (period === 'custom' && fromDate && toDate) {
      qs.set('from', fromDate);
      qs.set('to', toDate);
    } else {
      qs.set('period', period === 'custom' ? 'today' : period);
    }
    if (branchId) qs.set('branch_id', branchId);
    return qs.toString();
  }, [period, fromDate, toDate, branchId]);

  useEffect(() => {
    if (!canView) return;
    if (period === 'custom' && (!fromDate || !toDate)) return;
    let active = true;
    const q = buildQuery();
    Promise.all([
      api<SalesBreakdown>(`/reports/sales/breakdown?${q}`),
      api<VatReport>(`/reports/vat?${q}`),
      api<PnlReport>(`/reports/pnl?${q}`),
      api<{ items: Branch[] }>('/branches').catch(() => ({ items: [] })),
    ])
      .then(([sRes, vRes, pRes, brRes]) => {
        if (!active) return;
        setSales(sRes);
        setVat(vRes);
        setPnl(pRes);
        setBranches(brRes.items ?? []);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [canView, period, fromDate, toDate, buildQuery, t]);

  async function download(format: 'csv' | 'pdf') {
    setExporting(true);
    try {
      const q = buildQuery();
      const blob = await apiBlob(`/reports/export?dataset=${tab}&format=${format}&${q}`);
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `riwaq-${tab}.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t('errors.unexpected'));
    } finally {
      setExporting(false);
    }
  }

  const salesTrendOption = useCallback(
    (tk: ThemeTokens) => ({
      color: [tk.primary],
      tooltip: {
        trigger: 'axis',
        backgroundColor: tk.surface,
        borderColor: tk.border,
        textStyle: { color: tk.text },
      },
      grid: { left: 68, right: 24, top: 20, bottom: 32 },
      xAxis: {
        type: 'category',
        data: (sales?.series ?? []).map((s) => s.bucket),
        axisLine: { lineStyle: { color: tk.border } },
        axisLabel: { color: tk.textMuted },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: tk.textMuted, formatter: `{value} ${t('reports.sar')}` },
        splitLine: { lineStyle: { color: tk.border } },
      },
      series: [
        {
          name: t('reports.grossSales'),
          type: 'bar',
          data: (sales?.series ?? []).map((s) => sar(s.gross_halalas)),
          barMaxWidth: 36,
        },
      ],
    }),
    [sales, t],
  );

  const paymentOption = useCallback(
    (tk: ThemeTokens) => ({
      color: [tk.primary, tk.accent, tk.info, tk.success, tk.danger],
      tooltip: {
        trigger: 'item',
        backgroundColor: tk.surface,
        borderColor: tk.border,
        textStyle: { color: tk.text },
      },
      legend: { bottom: 0, textStyle: { color: tk.text } },
      series: [
        {
          name: t('reports.byPayment'),
          type: 'pie',
          radius: ['42%', '70%'],
          label: { show: false },
          data: (sales?.by_payment_method ?? []).map((p) => ({
            name: p.label,
            value: sar(p.amount_halalas),
          })),
        },
      ],
    }),
    [sales, t],
  );

  const pnlOption = useCallback(
    (tk: ThemeTokens) => ({
      color: [tk.primary, tk.danger, tk.accent],
      tooltip: {
        trigger: 'axis',
        backgroundColor: tk.surface,
        borderColor: tk.border,
        textStyle: { color: tk.text },
      },
      grid: { left: 68, right: 24, top: 20, bottom: 32 },
      xAxis: {
        type: 'category',
        data: [t('reports.netSalesExVat'), t('reports.totalExpenses'), pnl?.net_profit_label ?? t('reports.estimatedProfit')],
        axisLine: { lineStyle: { color: tk.border } },
        axisLabel: { color: tk.textMuted },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: tk.textMuted, formatter: `{value} ${t('reports.sar')}` },
        splitLine: { lineStyle: { color: tk.border } },
      },
      series: [
        {
          type: 'bar',
          barMaxWidth: 44,
          data: [
            sar(pnl?.net_sales_ex_vat_halalas ?? 0),
            sar(pnl?.total_expenses_halalas ?? 0),
            sar(pnl?.estimated_net_profit_halalas ?? 0),
          ],
        },
      ],
    }),
    [pnl, t],
  );

  const expensesCatOption = useCallback(
    (tk: ThemeTokens) => ({
      color: [tk.accent],
      tooltip: {
        trigger: 'axis',
        backgroundColor: tk.surface,
        borderColor: tk.border,
        textStyle: { color: tk.text },
      },
      grid: { left: 68, right: 24, top: 20, bottom: 32 },
      xAxis: {
        type: 'category',
        data: (pnl?.expenses_by_category ?? []).map((c) => c.label),
        axisLine: { lineStyle: { color: tk.border } },
        axisLabel: { color: tk.textMuted },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: tk.textMuted, formatter: `{value} ${t('reports.sar')}` },
        splitLine: { lineStyle: { color: tk.border } },
      },
      series: [
        {
          name: t('reports.tabs.expenses'),
          type: 'bar',
          barMaxWidth: 40,
          data: (pnl?.expenses_by_category ?? []).map((c) => sar(c.amount_halalas)),
        },
      ],
    }),
    [pnl, t],
  );

  if (!canView) {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <Card className="p-6 text-danger">{t('expenses.noPermission')}</Card>
      </div>
    );
  }

  const tabs: { key: TabKey; label: string }[] = [
    { key: 'sales', label: t('reports.tabs.sales') },
    { key: 'vat', label: t('reports.tabs.vat') },
    { key: 'pnl', label: t('reports.tabs.pnl') },
    { key: 'expenses', label: t('reports.tabs.expenses') },
  ];

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 p-4 md:p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-text">{t('reports.title')}</h1>
          <p className="mt-1 text-sm text-text-muted">{sales?.label ?? t('reports.subtitle')}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={exporting} onClick={() => void download('csv')}>
            {t('reports.exportCsv')}
          </Button>
          <Button variant="primary" disabled={exporting} onClick={() => void download('pdf')}>
            {t('reports.exportPdf')}
          </Button>
        </div>
      </div>

      <Card className="p-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
            <span>{t('reports.period')}</span>
            <select
              className={SELECT}
              value={period}
              onChange={(e) => setPeriod(e.target.value as PeriodKey)}
            >
              <option value="today">{t('reports.periods.today')}</option>
              <option value="yesterday">{t('reports.periods.yesterday')}</option>
              <option value="this_week">{t('reports.periods.this_week')}</option>
              <option value="this_month">{t('reports.periods.this_month')}</option>
              <option value="last_month">{t('reports.periods.last_month')}</option>
              <option value="custom">{t('reports.periods.custom')}</option>
            </select>
          </label>

          {period === 'custom' ? (
            <>
              <DateInput label={t('expenses.from')} kind="date" value={fromDate ?? ''} onChange={setFromDate} />
              <DateInput label={t('expenses.to')} kind="date" value={toDate ?? ''} onChange={setToDate} />
            </>
          ) : null}

          {branches.length > 0 ? (
            <label className="flex flex-col gap-1.5 text-sm font-medium text-text">
              <span>{t('expenses.branch')}</span>
              <select className={SELECT} value={branchId} onChange={(e) => setBranchId(e.target.value)}>
                <option value="">{t('expenses.allBranches')}</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.name}</option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      </Card>

      <div role="tablist" aria-label={t('reports.title')} className="flex flex-wrap gap-2">
        {tabs.map((item) => (
          <Button
            key={item.key}
            role="tab"
            aria-selected={tab === item.key}
            variant={tab === item.key ? 'primary' : 'secondary'}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </Button>
        ))}
      </div>

      {error ? (
        <div role="alert">
          <Card className="p-4 text-danger">{error}</Card>
        </div>
      ) : null}

      {loading ? (
        <div className="flex flex-col gap-4">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      ) : null}

      {!loading && tab === 'sales' && sales ? (
        <div role="tabpanel" className="flex flex-col gap-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <div className="text-sm text-text-muted">{t('reports.netSales')}</div>
              <div className="mt-2 text-2xl font-semibold text-text">
                <Money halalas={sales.net_sales_halalas} />
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-sm text-text-muted">{t('reports.grossSales')}</div>
              <div className="mt-2 text-2xl font-semibold text-text">
                <Money halalas={sales.gross_halalas} />
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-sm text-text-muted">{t('reports.vatCollected')}</div>
              <div className="mt-2 text-2xl font-semibold text-text">
                <Money halalas={sales.vat_halalas} />
              </div>
            </Card>
            <Card className="p-4">
              <div className="text-sm text-text-muted">{t('reports.ordersCount')}</div>
              <div className="mt-2 text-2xl font-semibold text-text">{sales.orders_count}</div>
              <div className="mt-1 text-xs text-text-muted">
                {t('reports.avgInvoice')}: <Money halalas={sales.avg_invoice_halalas} />
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <h2 className="mb-3 text-base font-semibold text-text">{t('reports.salesTrend')}</h2>
              {sales.series.length === 0 ? (
                <EmptyState illustration={<ChartBar aria-hidden className="size-8 text-primary" />} text={t('reports.noData')} />
              ) : (
                <EChart option={salesTrendOption} ariaLabel={t('reports.salesTrend')} />
              )}
            </Card>
            <Card className="p-4">
              <h2 className="mb-3 text-base font-semibold text-text">{t('reports.byPayment')}</h2>
              {sales.by_payment_method.length === 0 ? (
                <EmptyState illustration={<ChartBar aria-hidden className="size-8 text-primary" />} text={t('reports.noData')} />
              ) : (
                <EChart option={paymentOption} ariaLabel={t('reports.byPayment')} />
              )}
            </Card>
          </div>

          <Card className="p-4">
            <h2 className="mb-3 text-base font-semibold text-text">{t('reports.topProducts')}</h2>
            {sales.top_products.length === 0 ? (
              <p className="text-sm text-text-muted">{t('reports.noData')}</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-start text-sm">
                  <thead>
                    <tr className="border-b border-border text-text-muted">
                      <th className="py-2 text-start font-medium">{t('reports.productName')}</th>
                      <th className="py-2 text-start font-medium">{t('reports.quantity')}</th>
                      <th className="py-2 text-start font-medium">{t('reports.amount')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sales.top_products.map((p) => (
                      <tr key={p.name} className="border-b border-border last:border-b-0">
                        <td className="py-2 text-text wrap-break-word">{p.name}</td>
                        <td className="py-2 text-text">{(p.qty_milli / 1000).toFixed(2)}</td>
                        <td className="py-2 text-text"><Money halalas={p.gross} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      ) : null}

      {!loading && tab === 'vat' && vat ? (
        <div role="tabpanel">
          <Card className="p-4">
            <h2 className="mb-4 text-lg font-semibold text-text">{t('reports.vatReturnTitle')}</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-start text-sm">
                <tbody>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.stdNet')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.standard_sales_net_halalas} /></td>
                  </tr>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.stdVat')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.standard_sales_vat_halalas} /></td>
                  </tr>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.zeroNet')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.zero_sales_net_halalas} /></td>
                  </tr>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.refundsVat')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.refunds_vat_halalas} /></td>
                  </tr>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.netOutputVat')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.net_output_vat_halalas} /></td>
                  </tr>
                  <tr className="border-b border-border">
                    <td className="py-3 text-text">{t('reports.vatRows.inputVat')}</td>
                    <td className="py-3 text-end font-medium text-text"><Money halalas={vat.input_vat_halalas} /></td>
                  </tr>
                  <tr>
                    <td className="py-3 font-semibold text-text">{t('reports.vatRows.netDue')}</td>
                    <td className="py-3 text-end text-lg font-semibold text-primary"><Money halalas={vat.net_vat_due_halalas} /></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      ) : null}

      {!loading && tab === 'pnl' && pnl ? (
        <div role="tabpanel" className="flex flex-col gap-6">
          <Card className="p-4">
            <h2 className="mb-3 text-base font-semibold text-text">{t('reports.pnlChartTitle')}</h2>
            <EChart option={pnlOption} ariaLabel={t('reports.pnlChartTitle')} />
          </Card>
          <Card className="p-4">
            <table className="w-full text-start text-sm">
              <tbody>
                <tr className="border-b border-border">
                  <td className="py-3 text-text">{t('reports.netSalesExVat')}</td>
                  <td className="py-3 text-end font-medium text-text"><Money halalas={pnl.net_sales_ex_vat_halalas} /></td>
                </tr>
                <tr className="border-b border-border">
                  <td className="py-3 text-text">{pnl.cogs_label}</td>
                  <td className="py-3 text-end font-medium text-text"><Money halalas={pnl.estimated_cogs_halalas} /></td>
                </tr>
                <tr className="border-b border-border">
                  <td className="py-3 text-text">{t('reports.totalExpenses')}</td>
                  <td className="py-3 text-end font-medium text-text"><Money halalas={pnl.total_expenses_halalas} /></td>
                </tr>
                <tr>
                  <td className="py-3 font-semibold text-text">{pnl.net_profit_label}</td>
                  <td className="py-3 text-end text-lg font-semibold text-primary"><Money halalas={pnl.estimated_net_profit_halalas} /></td>
                </tr>
              </tbody>
            </table>
          </Card>
        </div>
      ) : null}

      {!loading && tab === 'expenses' && pnl ? (
        <div role="tabpanel" className="flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-text">{t('reports.expensesByCategory')}</h2>
            <Link
              to="/expenses"
              className="inline-flex min-h-11 items-center rounded-button border border-border bg-surface px-4 text-sm font-medium text-primary hover:bg-surface-2"
            >
              {t('reports.manageExpenses')}
            </Link>
          </div>
          <Card className="p-4">
            {pnl.expenses_by_category.length === 0 ? (
              <EmptyState illustration={<ChartBar aria-hidden className="size-8 text-primary" />} text={t('expenses.empty')} />
            ) : (
              <EChart option={expensesCatOption} ariaLabel={t('reports.expensesByCategory')} />
            )}
          </Card>
        </div>
      ) : null}
    </div>
  );
}
