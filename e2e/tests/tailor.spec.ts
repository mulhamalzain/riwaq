import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 4 (M9.3): tailor saves a customer's measurements -> work order with a deposit ->
// the deposit is collected at the cashier -> delivered -> the remaining amount is collected.
test.use({ serviceWorkers: 'block' });

test('path 4: measurements, order with deposit, delivery, remaining paid @api', async ({ page }) => {
  test.slow(); // sign-up, shift, two forms, two payments
  await signupOwner(page, 'خياط المسار', 'tailor_men');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();

  await openNav(page, 'مقاسات العملاء');
  await page.getByRole('link', { name: 'مقاس جديد' }).click();
  await page.getByLabel('اسم العميل').fill('محمد العتيبي');
  await page.getByLabel('الطول بالسنتيمتر').fill('150');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('cell', { name: 'محمد العتيبي' })).toBeVisible();

  await openNav(page, 'طلبات التفصيل');
  await page.getByRole('link', { name: 'طلب تفصيل جديد' }).click();
  await expect(page.getByLabel('المتبقي')).toHaveCount(0); // computed by the server, not typed
  await page.getByLabel('اسم العميل').fill('محمد العتيبي');
  await page.getByLabel('المبلغ').fill('300');
  await page.getByLabel('العربون').fill('100');
  await page.getByRole('button', { name: 'حفظ' }).click();

  const stage = (name: string) => page.getByRole('region', { name, exact: true });
  await stage('قص').getByRole('link', { name: 'دفع العربون' }).click();
  await expect(page.getByText('عربون: محمد العتيبي')).toBeVisible();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('عربون: محمد العتيبي');
  await expect(page.locator('article.receipt')).toContainText('100.00');

  await openNav(page, 'طلبات التفصيل');
  await expect(stage('قص').getByText(/المتبقي للدفع/)).toContainText('200.00');
  for (const next of ['خياطة', 'تشطيب', 'جاهز', 'سُلّم']) {
    await page.getByRole('button', { name: `نقل إلى «${next}»` }).click();
    await expect(stage(next).getByText('محمد العتيبي')).toBeVisible();
  }
  await stage('سُلّم').getByRole('link', { name: 'دفع المتبقي' }).click();
  await expect(page.getByText('المتبقي: محمد العتيبي')).toBeVisible();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('200.00');

  await openNav(page, 'طلبات التفصيل');
  await expect(stage('سُلّم').getByText('مدفوعة', { exact: true })).toBeVisible();
  await expect(stage('سُلّم').getByRole('link', { name: /دفع/ })).toHaveCount(0);
  await expectNothingClipped(page, 'tailor board');
});
