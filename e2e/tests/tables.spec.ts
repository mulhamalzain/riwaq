import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 6, first part (M10.1): a restaurant takes an order on a table, sends it to the
// kitchen, adds a second round, then the table waits for the bill. Payment comes in M10.4.
test.use({ serviceWorkers: 'block' });

test('order on a table in two rounds, then «طلب الحساب» @api', async ({ page }) => {
  test.slow(); // sign-up, shift, two rounds
  await signupOwner(page, 'مطعم الطاولات', 'restaurant');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await openNav(page, 'الطاولات');

  const table = (name: string) => page.getByRole('link', { name: new RegExp(`^${name}`) });
  await expect(table('طاولة 1')).toContainText('متاحة');
  await table('طاولة 1').click();
  await expect(page.getByRole('heading', { name: 'طاولة 1' })).toBeVisible();
  await page.getByRole('button', { name: /^كباب لحم/ }).click();
  const send = page.getByRole('button', { name: 'إرسال للمطبخ' });
  if (!(await send.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await send.click();
  await expect(page.getByRole('status').filter({ hasText: 'أُرسل الطلب إلى المطبخ.' })).toBeVisible();

  await openNav(page, 'الطاولات');
  await expect(table('طاولة 1')).toContainText('مشغولة');
  await table('طاولة 1').click();
  await expect(page.getByRole('region', { name: 'طلبات الطاولة' })).toContainText('كباب لحم');
  await page.getByRole('button', { name: /^لبن/ }).click();
  if (!(await send.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await send.click();
  await expect(page.getByRole('region', { name: 'طلبات الطاولة' })).toContainText('لبن');
  await page.getByRole('button', { name: 'طلب الحساب' }).click();

  await openNav(page, 'الطاولات');
  await expect(table('طاولة 1')).toContainText('تنتظر الحساب');
  await expect(table('طاولة 2')).toContainText('متاحة');
  await expectNothingClipped(page, 'tables');
});
