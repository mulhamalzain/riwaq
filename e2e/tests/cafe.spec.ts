import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { openNav, signupOwner, showAllLinks } from './auth-helpers';
import { latinWords, settle, visibleStrings } from './helpers';

// PRD 9 / 11.2: the cafe template's screens are drawn from config; a custom entity
// (external orders) works end to end through list, form, stage board and calendar.
/** Next month in Riyadh: a fixed date (01/12/2026) broke this test once that month began. */
function nextMonth(): { mm: string; yyyy: string; title: RegExp } {
  const [y, m] = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Riyadh' }).format(new Date()).split('-').map(Number) as [number, number];
  const d = new Date(Date.UTC(y, m, 1));
  const name = new Intl.DateTimeFormat('ar-SA-u-ca-gregory-nu-latn', { month: 'long', timeZone: 'UTC' }).format(d);
  return { mm: String(d.getUTCMonth() + 1).padStart(2, '0'), yyyy: String(d.getUTCFullYear()), title: new RegExp(`${name} ${d.getUTCFullYear()}`) };
}

test('cafe: config-driven screens, create, move on the board, calendar @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الإعدادات', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await showAllLinks(page);
  for (const label of ['الرئيسية', 'المنتجات', 'العملاء', 'الفواتير', 'لوحة الطلبات الخارجية', 'الطلبات الخارجية', 'مواعيد التسليم']) {
    await expect(nav.getByRole('link', { name: label, exact: true })).toBeVisible();
  }

  await openNav(page, 'المنتجات');
  await expect(page.getByRole('heading', { level: 1, name: 'المنتجات' })).toBeVisible();
  // UX-1.1: the products screen shows the shop's real products (it used to be a dead end).
  await expect(page.getByRole('link', { name: 'لاتيه', exact: true })).toBeVisible();

  // Custom entity: create through the generated form.
  await openNav(page, 'الطلبات الخارجية');
  await expect(page.getByText('لا توجد عناصر بعد.')).toBeVisible();
  await page.getByRole('link', { name: 'طلب خارجي جديد' }).click();
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'هذا الحقل مطلوب.' }).first()).toBeVisible();

  await page.getByLabel('اسم الجهة').fill('شركة الأفق');
  await page.getByLabel('رقم التواصل').fill('0551234567');
  await page.getByLabel('المبلغ').fill('1250.50');
  const next = nextMonth();
  const due = page.getByRole('group', { name: 'موعد التسليم' });
  await due.getByLabel('اليوم').selectOption('1');
  await due.getByLabel('الشهر').selectOption(next.mm);
  await due.getByLabel('السنة').fill(next.yyyy);
  await due.getByLabel('الساعة').selectOption('10');
  await due.getByLabel('الدقيقة').selectOption('00');
  await page.getByRole('button', { name: 'حفظ' }).click();

  const table = page.getByRole('table', { name: 'الطلبات الخارجية' });
  await expect(table.getByRole('cell', { name: 'شركة الأفق' })).toBeVisible();
  await expect(table.getByText('1,250.50')).toBeVisible();
  await expect(table.getByText(`01/${next.mm}/${next.yyyy} · 10:00 ص`)).toBeVisible();
  await expect(table.getByText('جديد')).toBeVisible();

  // Stage board: move with the accessible button.
  await openNav(page, 'لوحة الطلبات الخارجية');
  const fresh = page.getByRole('region', { name: 'جديد' });
  await expect(fresh.getByText('شركة الأفق')).toBeVisible();
  await fresh.getByRole('button', { name: 'نقل إلى «قيد التجهيز»' }).click();
  await expect(page.getByRole('region', { name: 'قيد التجهيز' }).getByText('شركة الأفق')).toBeVisible();

  // Calendar: shows on its Riyadh day.
  await openNav(page, 'مواعيد التسليم');
  await page.getByRole('button', { name: 'الشهر التالي' }).click();
  await expect(page.getByRole('heading', { name: next.title })).toBeVisible();
  const day1 = page.getByRole('gridcell').filter({ hasText: /^1شركة الأفق/ });
  await expect(day1).toBeVisible();
  // Desktop: in the day cell; phones: in the month list under the grid. Visible once either way.
  await expect(page.getByText('شركة الأفق', { exact: true }).filter({ visible: true })).toHaveCount(1);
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
