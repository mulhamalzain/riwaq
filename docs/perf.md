# تقرير الأداء وخطط الاستعلام (`EXPLAIN`) — رِواق

## 1. أحجام الحزم المبنّاة (Vite Production Build — gzip)
- الحزمة الأساسية `index-*.js`: **88.60 kB** مضغوطة (`287.34 kB` خام).
- المنيو العام `/s/:slug` (`PublicMenuPage-*.js`): **4.96 kB** مضغوطة (الإجمالي الأولي ~**93.56 kB** < الحد **150 KB**).
- الكاشير `/pos` (`PosPage-*.js`): **12.14 kB** مضغوطة (الإجمالي الأولي < الحد **250 KB**).
- لوحة التقارير `/reports` (`ReportsPage-*.js` مع ECharts): **191.96 kB** مضغوطة، محمّلة كسولًا (`React.lazy`) عند فتح `/reports` فقط.

## 2. نتائج Lighthouse الفعلية على بناء الإنتاج المحلي (`http://localhost:8080`)
- **`/` (Desktop):** Performance **82** · Accessibility **100** · Best Practices **100** (CLS **0.032**).
  - ملاحظة: على المحاكاة الافتراضية للجوال 4G كان Performance **27** (FCP `5.6s`, LCP `9.2s`) بسبب محاكاة شبكة 4G البطيئة على الخطوط العربية المضمنة وحزمة التمهيد.
- **`/s/e2e-menu-cafe` (Desktop):** Performance **91** · Accessibility **100** · Best Practices **100**.
- **`/pos`:** شاشة محمية بالجلسة (تُعيد التوجيه إلى `/login` دون جلسة مصادقة)، وتُختبر وظيفيًا عبر Playwright E2E.

## 3. خطط `EXPLAIN` لأثقل 10 استعلامات (PostgreSQL 16 — `riwaq-postgres-1`)
> ملاحظة: في التنفيذ الفعلي داخل التطبيق تُضاف تلقائيًا شروط `tenant_id` عبر سياسات `FORCE RLS` لتستفيد من الفهارس المركبة لكل جدول (مثل `ix_expenses_tenant_date`).

```text
1) products (ORDER BY name LIMIT 100):
Limit  (cost=7249.60..7261.27 rows=100 width=59)
  ->  Gather Merge -> Sort (name) -> Parallel Seq Scan on products (Filter: deleted_at IS NULL)

2) orders (last 30 days, ORDER BY created_at DESC LIMIT 50):
Limit  (cost=594.05..594.18 rows=50 width=38)
  ->  Sort (created_at DESC) -> Seq Scan on orders (Filter: created_at >= now() - '30 days')

3) orders aggregate (paid, non-training, 30 days):
Aggregate  (cost=409.15..409.16 rows=1 width=24)
  ->  Seq Scan on orders (Filter: NOT training AND status = 'paid' AND created_at >= now() - '30 days')

4) invoices (ORDER BY issued_at DESC LIMIT 50):
Limit  (cost=958.81..958.93 rows=50 width=46)
  ->  Sort (issued_at DESC) -> Seq Scan on invoices

5) expenses (ORDER BY expense_date DESC LIMIT 50):
Limit  (cost=9.50..9.51 rows=2 width=92)
  ->  Sort (expense_date DESC) -> Bitmap Heap Scan on expenses -> Bitmap Index Scan on ix_expenses_tenant_date

6) quotes (ORDER BY created_at DESC LIMIT 50):
Limit  (cost=19.94..20.07 rows=50 width=96)
  ->  Sort (created_at DESC) -> Seq Scan on quotes

7) cash_sessions (open sessions LIMIT 10):
Limit  (cost=275.26..275.28 rows=10 width=32)
  ->  Sort (opened_at DESC) -> Seq Scan on cash_sessions (Filter: closed_at IS NULL)

8) customers (ORDER BY created_at DESC LIMIT 50):
Limit  (cost=34.76..34.88 rows=50 width=49)
  ->  Sort (created_at DESC) -> Seq Scan on customers (Filter: deleted_at IS NULL)

9) online_orders (ORDER BY created_at DESC LIMIT 50):
Limit  (cost=16.48..16.61 rows=50 width=60)
  ->  Sort (created_at DESC) -> Seq Scan on online_orders

10) stock_ledger (ORDER BY created_at DESC LIMIT 50):
Limit  (cost=629.12..629.25 rows=50 width=40)
  ->  Sort (created_at DESC) -> Seq Scan on stock_ledger
```
