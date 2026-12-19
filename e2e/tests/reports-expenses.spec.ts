import { expect, test } from '@playwright/test';
import { loginWithOtp, openNav, randomPhone, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

test('M14.1–M14.3: expenses, reports reconciliation, CSV export, and cashier 403 @api', async ({ page, context }) => {
  test.slow();
  await signupOwner(page, 'مطعم رواق للتقارير', 'restaurant');

  // 1) Open shift & sell 1 كباب لحم (32.00 SAR gross)
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^كباب لحم/ }).click();
  const payBtn = page.getByRole('button', { name: 'دفع', exact: true });
  if (!(await payBtn.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await payBtn.click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toBeVisible();

  // 2) Record an expense with 15.00 SAR input VAT
  await openNav(page, 'المصروفات');
  await expect(page.getByText('لا توجد مصروفات في هذه الفترة.')).toBeVisible();
  await page.getByRole('button', { name: 'إضافة مصروف' }).first().click();
  await page.getByLabel(/الوصف/).fill('إيجار شهري');
  await page.getByLabel(/المبلغ/).fill('115');
  await page.getByLabel(/الضريبة/).fill('15');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByText('إيجار شهري')).toBeVisible();
  await expectNothingClipped(page, 'expenses');

  // 3) Open /reports and check all tabs + CSV download
  await openNav(page, 'التقارير');
  await expect(page.getByRole('heading', { level: 1, name: 'التقارير' })).toBeVisible();
  await expect(page.getByText('32.00').first()).toBeVisible();
  await expectNothingClipped(page, 'reports sales');

  const dlPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'تصدير CSV' }).click();
  const dl = await dlPromise;
  expect(dl.suggestedFilename()).toContain('.csv');

  await page.getByRole('tab', { name: 'ضريبة القيمة المضافة' }).click();
  await expect(page.getByText('صافي الضريبة المستحقة')).toBeVisible();
  await expect(page.getByText('15.00').first()).toBeVisible();
  await expectNothingClipped(page, 'reports vat');

  await page.getByRole('tab', { name: 'الأرباح والخسائر' }).click();
  await expect(page.getByText('صافي الربح (تقديري)')).toBeVisible();
  await expect(page.getByText('115.00').first()).toBeVisible();
  await expectNothingClipped(page, 'reports pnl');

  await page.getByRole('tab', { name: 'المصروفات' }).click();
  await expect(page.getByRole('link', { name: 'إدارة المصروفات' })).toBeVisible();
  await expectNothingClipped(page, 'reports expenses');

  // 4) Cashier cannot access /reports or /expenses
  const cashierPhone = randomPhone();
  await page.evaluate(async (phone) => {
    const r = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: { 'X-Riwaq-CSRF': '1' }, credentials: 'same-origin' });
    const { access_token } = (await r.json()) as { access_token: string };
    await fetch('/api/v1/staff', {
      method: 'POST',
      headers: { Authorization: `Bearer ${access_token}`, 'Content-Type': 'application/json', 'X-Riwaq-CSRF': '1' },
      body: JSON.stringify({ display_name: 'كاشير التقارير', phone, role_key: 'cashier' }),
    });
  }, cashierPhone);

  const cashierCtx = await context.browser()!.newContext();
  try {
    const cPage = await cashierCtx.newPage();
    await loginWithOtp(cPage, cashierPhone);
    await expect(cPage).toHaveURL(/\/(home|pos)/);
    await cPage.goto('/reports');
    await expect(cPage.getByText('ليس لديك صلاحية لهذا الإجراء.')).toBeVisible();
    await cPage.goto('/expenses');
    await expect(cPage.getByText('ليس لديك صلاحية لهذا الإجراء.')).toBeVisible();
  } finally {
    await cashierCtx.close();
  }
});
