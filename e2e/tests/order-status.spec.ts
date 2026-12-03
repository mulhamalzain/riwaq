import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M10.3 (PRD 13.8): the customers' screen shows order numbers «قيد التحضير» and «جاهز», live.
test.use({ serviceWorkers: 'block' });

test('order status screen moves the number to «جاهز» live @api', async ({ page, context }) => {
  test.slow(); // sign-up, shift, three tabs' worth of steps
  await signupOwner(page, 'مطعم الحالة', 'restaurant');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await openNav(page, 'الطاولات');
  await page.getByRole('link', { name: /^طاولة 1/ }).click();
  await page.getByRole('button', { name: /^شيش طاووق/ }).click();
  const send = page.getByRole('button', { name: 'إرسال للمطبخ' });
  if (!(await send.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await send.click();
  await expect(page.getByRole('region', { name: 'طلبات الطاولة' })).toBeVisible();

  await openNav(page, 'شاشة المطبخ');
  const [status] = await Promise.all([
    context.waitForEvent('page'),
    page.getByRole('link', { name: 'شاشة حالة الطلبات' }).click(),
  ]);
  const preparing = status.getByRole('region', { name: 'قيد التحضير' });
  const ready = status.getByRole('region', { name: 'جاهز' });
  await expect(preparing.getByText('1', { exact: true })).toBeVisible();
  await expect(ready.getByText('1', { exact: true })).toHaveCount(0);

  await page.getByRole('button', { name: 'بدأ التحضير' }).click();
  await expect(preparing.getByText('1', { exact: true })).toBeVisible(); // still preparing
  await page.getByRole('button', { name: 'جاهز' }).click();
  // Live: well under the 15 s safety timer.
  await expect(ready.getByText('1', { exact: true })).toBeVisible({ timeout: 5_000 });
  await expect(preparing.getByText('1', { exact: true })).toHaveCount(0);
  await expectNothingClipped(status, 'order status');
});
