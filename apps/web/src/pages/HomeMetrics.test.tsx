import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import '../i18n';
import { HomeMetrics, type HomeMetric } from './HomeMetrics';

const metrics: HomeMetric[] = [
  { key: 'low_stock', items: [{ name: 'حليب', qty_milli: 2000 }] },
  { key: 'sales_today', label: 'اليوم', net_sales: 3200, orders_count: 1 },
  { key: 'compare_yesterday', difference: 3200, first: { net_sales: 3200 }, second: { net_sales: 0 } },
  { key: 'top_products', items: [{ name: 'لاتيه', qty_milli: 2000, gross: 3200 }] },
];

describe('home metrics (M7.7d)', () => {
  it('renders the metrics in the given order with real values', () => {
    render(<HomeMetrics metrics={metrics} />);
    const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(['منتجات قاربت على النفاد', 'مبيعات اليوم', 'مقارنة بأمس', 'الأكثر مبيعًا اليوم']);
    expect(screen.getByText('حليب')).toBeInTheDocument();
    expect(screen.getByText(/عدد العمليات: 1/)).toBeInTheDocument();
    expect(screen.getByText(/أكثر من أمس/)).toBeInTheDocument();
    expect(within(screen.getByRole('list', { name: 'الأكثر مبيعًا اليوم' })).getByText('لاتيه')).toBeInTheDocument();
  });

  it('says plainly when nothing is low', () => {
    render(<HomeMetrics metrics={[{ key: 'low_stock', items: [] }]} />);
    expect(screen.getByText('لا توجد منتجات قاربت على النفاد.')).toBeInTheDocument();
  });
});
