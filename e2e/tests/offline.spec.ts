import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// PRD 18.2 #13 / 15.1: 20 sales without internet -> reconnect -> each sale arrives exactly
// once (idempotency keys), totals and counts match.
test('path 13: 20 offline sales sync once each after reconnecting @api', async ({ page, context }) => {
  // PRD path 13 requires 20 sales (~80 interactions). Measured: passes in Chromium within 30s,
  // WebKit needs ~60s for the same steps (passes with more time); this test only gets 3x.
  test.slow();
  await signupOwner(page, 'مقهى بلا إنترنت', 'cafe');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  const status = page.getByRole('status', { name: 'حالة الاتصال' });
  await expect(status).toContainText('متصل');

  await context.setOffline(true);
  await expect(status).toContainText('بدون إنترنت');
  const started = Date.now();
  for (let i = 0; i < 20; i++) {
    await page.getByRole('button', { name: /^ماء/ }).click();
    await page.getByRole('button', { name: 'دفع', exact: true }).click();
    await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
    await expect(page.getByRole('heading', { name: 'تعذّر الاتصال. سنحفظ العملية ونرسلها عند عودة الإنترنت.' })).toBeVisible();
    await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  }
  test.info().annotations.push({ type: 'offline-20-sales-ms', description: String(Date.now() - started) });
  await expect(status).toContainText('بدون إنترنت — 20 عملية بانتظار الإرسال');

  await context.setOffline(false);
  await expect(status).toContainText('متصل', { timeout: 20_000 });
  await expect(status).not.toContainText('بانتظار الإرسال');

  // Exactly 20 sales arrived (no duplicates, none lost), for 20 x 2.00 = 40.00.
  await page.getByRole('link', { name: 'إغلاق الصندوق' }).click();
  await expect(page.getByRole('heading', { name: 'إغلاق الصندوق' })).toBeVisible();
  await page.getByRole('button', { name: 'إغلاق الصندوق' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'إغلاق الصندوق' }).click();
  const report = page.getByRole('heading', { name: 'تقرير الوردية' }).locator('..');
  await expect(report.getByText('عدد المبيعات').locator('..')).toContainText('20');
  await expect(report).toContainText('40.00');
});

// Owner rule 2026-12-14: a sale with a discount code (or a gift card) is never kept for later:
// the server could refuse it after the customer paid. The till says why and keeps the cart.
test('a discount code needs the internet: nothing is queued @api', async ({ page, context }) => {
  test.slow(); // sign-up, code, shift, sale
  await signupOwner(page, 'مقهى الرمز بلا اتصال', 'cafe');
  await openNav(page, 'الولاء');
  await page.getByRole('button', { name: 'إضافة رمز خصم' }).click();
  const dialog = page.getByRole('dialog', { name: 'إضافة رمز خصم' });
  await dialog.getByLabel('الرمز').fill('TEN');
  await dialog.getByLabel('النسبة المئوية').fill('10');
  await dialog.getByRole('button', { name: 'إضافة', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُضيف الرمز TEN.' })).toBeVisible();

  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  await page.getByRole('button', { name: 'بطاقة هدية أو رمز خصم' }).click();
  await page.getByLabel('رمز الخصم').fill('TEN');
  await page.getByRole('button', { name: 'تطبيق الرمز' }).click();
  await expect(page.getByText('خصم الرمز TEN')).toBeVisible();

  const status = page.getByRole('status', { name: 'حالة الاتصال' });
  await context.setOffline(true);
  await expect(status).toContainText('بدون إنترنت');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'بطاقات الهدايا ورموز الخصم تحتاج اتصالًا بالإنترنت' })).toBeVisible();
  await expect(status).not.toContainText('بانتظار الإرسال');

  await context.setOffline(false);
  await expect(status).toContainText('متصل');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('لاتيه');
});
