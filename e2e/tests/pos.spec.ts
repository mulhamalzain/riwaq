import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { signupOwner } from './auth-helpers';
import { latinWords, visibleStrings } from './helpers';

async function openShift(page: Page, amount: string): Promise<void> {
  await page.getByRole('navigation', { name: 'القائمة الرئيسية' }).getByRole('link', { name: 'الكاشير' }).click();
  await expect(page.getByRole('heading', { name: 'فتح الصندوق' })).toBeVisible();
  await page.getByLabel('المبلغ الافتتاحي').fill(amount);
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();
}

// PRD 18.2 #1: sign up a cafe -> first cash sale -> receipt, in under 5 minutes;
// PRD 1.4: a single-product cash sale takes 3 taps.
test('path 1: cafe signup to first cash sale and receipt @api', async ({ page }) => {
  const started = Date.now();
  await signupOwner(page, 'مقهى أول بيعة', 'cafe');
  await openShift(page, '100');

  let taps = 0;
  await page.getByRole('button', { name: /^لاتيه/ }).click(); taps++;
  // Desktop/tablet: the cart's pay button; phone: the cart bar's pay button (one is visible).
  await expect(page.getByRole('button', { name: 'دفع', exact: true })).toBeEnabled();
  await page.getByRole('button', { name: 'دفع', exact: true }).click(); taps++;
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click(); taps++;

  await expect(page.getByText('تمت عملية البيع')).toBeVisible();
  const receipt = page.locator('article.receipt');
  await expect(receipt.getByRole('heading', { name: 'فاتورة ضريبية مبسطة' })).toBeVisible();
  await expect(receipt.getByText('000001')).toBeVisible();
  await expect(receipt.getByText('مقهى أول بيعة')).toBeVisible();
  await expect(receipt.getByText('16.00').first()).toBeVisible();
  expect(taps).toBeLessThanOrEqual(3);
  expect(Date.now() - started).toBeLessThan(5 * 60_000);

  // The cashier and receipt screens are Arabic-only and pass axe.
  const offenders = (await visibleStrings(page)).filter((s) => latinWords(s).length > 0);
  expect(offenders).toEqual([]);
  const axe = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).analyze();
  expect(axe.violations.filter((v) => v.impact === 'critical' || v.impact === 'serious').map((v) => v.id)).toEqual([]);
});

// PRD 18.2 #14: partial refund -> credit note referencing the original invoice.
test('path 14: partial refund issues a credit note @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الاسترجاع', 'cafe');
  await openShift(page, '50');
  const latte = page.getByRole('button', { name: /^لاتيه/ });
  await latte.click();
  await latte.click();
  await latte.click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt').getByText('48.00').first()).toBeVisible();

  await page.getByRole('button', { name: 'استرجاع', exact: true }).click();
  await page.getByLabel('كمية لاتيه المسترجعة').fill('1');
  await page.getByLabel('سبب الاسترجاع').fill('طلب خاطئ');
  await page.getByRole('button', { name: 'تأكيد الاسترجاع' }).click();

  await expect(page.getByText('تم الاسترجاع')).toBeVisible();
  const note = page.locator('article.receipt');
  await expect(note.getByRole('heading', { name: 'إشعار دائن' })).toBeVisible();
  await expect(note.getByText('000002')).toBeVisible();
  await expect(note.getByText('16.00').first()).toBeVisible();
  await expect(note.getByText('طلب خاطئ')).toBeVisible();
});

// PRD 18.2 #15: open shift -> sales -> close with a counted difference -> report.
test('path 15: shift open, sale, close with variance, report @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الوردية', 'cafe');
  await openShift(page, '100');
  await page.getByRole('button', { name: /^شاي كرك/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: '10', exact: true }).click();
  await expect(page.getByText('الباقي').locator('..')).toContainText('5.00');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await page.getByRole('button', { name: 'بيعة جديدة' }).click();

  await page.getByRole('link', { name: 'إغلاق الصندوق' }).click();
  await expect(page.getByRole('heading', { name: 'إغلاق الصندوق' })).toBeVisible();
  // Expected cash: 100.00 + 5.00 = 105.00; count 100 + 4 x 1 = 104.00 -> variance -1.00
  await page.getByLabel('فئة 100').fill('1');
  await page.getByLabel('فئة 1', { exact: true }).fill('4');
  await page.getByRole('button', { name: 'إغلاق الصندوق' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'إغلاق الصندوق' }).click();

  await expect(page.getByRole('heading', { name: 'أُغلق الصندوق' })).toBeVisible();
  const report = page.getByRole('heading', { name: 'تقرير الوردية' }).locator('..');
  await expect(report).toContainText('105.00');
  await expect(report).toContainText('104.00');
  await expect(report).toContainText('-1.00');
  await expect(report).toContainText('عدد المبيعات');
});
