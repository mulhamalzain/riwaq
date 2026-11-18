import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';
import { latinWords, settle, visibleStrings } from './helpers';

// PRD 9 / 11.2: the cafe template's screens are drawn from config; a custom entity
// (external orders) works end to end through list, form, stage board and calendar.
test('cafe: config-driven screens, create, move on the board, calendar @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الإعدادات', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  for (const label of ['الرئيسية', 'المنتجات', 'العملاء', 'الفواتير', 'لوحة الطلبات الخارجية', 'الطلبات الخارجية', 'مواعيد التسليم']) {
    await expect(nav.getByRole('link', { name: label, exact: true })).toBeVisible();
  }

  // Core entity: honest empty state until the cashier milestone provides data.
  await nav.getByRole('link', { name: 'المنتجات' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'المنتجات' })).toBeVisible();
  await expect(page.getByText('تظهر البيانات هنا بعد تفعيل هذه الوحدة.')).toBeVisible();

  // Custom entity: create through the generated form.
  await nav.getByRole('link', { name: 'الطلبات الخارجية', exact: true }).click();
  await expect(page.getByText('لا توجد عناصر بعد.')).toBeVisible();
  await page.getByRole('link', { name: 'طلب خارجي جديد' }).click();
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'هذا الحقل مطلوب.' }).first()).toBeVisible();

  await page.getByLabel('اسم الجهة').fill('شركة الأفق');
  await page.getByLabel('رقم التواصل').fill('0551234567');
  await page.getByLabel('المبلغ').fill('1250.50');
  await page.getByLabel('موعد التسليم').fill('2026-12-01T10:00');
  await page.getByRole('button', { name: 'حفظ' }).click();

  const table = page.getByRole('table', { name: 'الطلبات الخارجية' });
  await expect(table.getByRole('cell', { name: 'شركة الأفق' })).toBeVisible();
  await expect(table.getByText('1,250.50')).toBeVisible();
  await expect(table.getByText('01/12/2026 · 10:00 ص')).toBeVisible();
  await expect(table.getByText('جديد')).toBeVisible();

  // Stage board: move with the accessible button.
  await nav.getByRole('link', { name: 'لوحة الطلبات الخارجية' }).click();
  const fresh = page.getByRole('region', { name: 'جديد' });
  await expect(fresh.getByText('شركة الأفق')).toBeVisible();
  await fresh.getByRole('button', { name: 'نقل إلى «قيد التجهيز»' }).click();
  await expect(page.getByRole('region', { name: 'قيد التجهيز' }).getByText('شركة الأفق')).toBeVisible();

  // Calendar: shows on its Riyadh day.
  await nav.getByRole('link', { name: 'مواعيد التسليم' }).click();
  await page.getByRole('button', { name: 'الشهر التالي' }).click();
  for (let i = 0; i < 24; i++) {
    if (await page.getByRole('heading', { name: /ديسمبر 2026/ }).isVisible()) break;
    await page.getByRole('button', { name: 'الشهر التالي' }).click();
  }
  const day1 = page.getByRole('gridcell').filter({ hasText: /^1شركة الأفق/ });
  await expect(day1).toBeVisible();
});

// One test per page (a single sweep of 7 pages with axe exceeded the 30s budget).
const PAGES = ['/home', '/app/external_orders', '/app/external_form', '/app/external_board',
  '/app/external_calendar', '/app/external_stats', '/app/products'];

for (const path of PAGES) {
  test(`generated page is Arabic-only and passes axe: ${path} @api`, async ({ page }) => {
    await signupOwner(page, 'مقهى الفحص', 'cafe');
    await page.goto(path);
    await settle(page);
    const offenders = (await visibleStrings(page)).filter((s) => latinWords(s).length > 0);
    expect(offenders, 'Latin text').toEqual([]);
    const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
    const blocking = results.violations.filter((v) => v.impact === 'critical' || v.impact === 'serious')
      .map((v) => ({ id: v.id, nodes: v.nodes.map((n) => n.target.join(' ')).slice(0, 3) }));
    expect(blocking).toEqual([]);
  });
}
