import { expect, test } from '@playwright/test';
import { openNav, readSms, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 2 (M9.2): car wash sign-up -> add a car by plate -> move it through the stages ->
// «سيارتك جاهزة» (fake adapter) -> pay.
test.use({ serviceWorkers: 'block' });

test('path 2: a car from waiting to «سيارتك جاهزة» to paid @api', async ({ page, context }) => {
  test.slow(); // sign-up, shift, board, call screen and payment
  const phone = `05${Math.floor(10_000_000 + Math.random() * 89_999_999)}`;
  await signupOwner(page, 'مغسلة المسار', 'car_wash');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();

  await openNav(page, 'طابور السيارات');
  await page.getByRole('link', { name: 'سيارة جديدة' }).click();
  await page.getByLabel('رقم اللوحة').fill('أ ب ج 1234');
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByLabel('نوع السيارة').fill('كامري');
  await page.getByRole('button', { name: 'حفظ' }).click();

  const stage = (name: string) => page.getByRole('region', { name, exact: true });
  await stage('في الانتظار').getByRole('button', { name: 'نقل إلى «قيد الغسيل»' }).click();
  await stage('قيد الغسيل').getByRole('button', { name: 'نقل إلى «جاهزة»' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُرسلت الرسالة إلى العميل.' })).toBeVisible();
  await expect.poll(() => readSms(phone)).toBe('سيارتك جاهزة — مغسلة المسار. رقم اللوحة: أ ب ج 1234.');

  // The call screen for a TV in the waiting area shows the plate.
  const tv = await context.newPage();
  await tv.goto('/call/car_board');
  await expect(tv.getByRole('heading', { level: 1, name: 'طابور السيارات' })).toBeVisible();
  await expect(tv.getByRole('region', { name: 'جاهزة', exact: true })).toContainText('أ ب ج 1234');
  await expect(tv.getByRole('button', { name: 'نقل' })).toHaveCount(0);
  await expectNothingClipped(tv, 'call screen');
  await tv.close();

  await stage('جاهزة').getByRole('link', { name: 'دفع' }).click();
  await expect(page.getByText('الدفع عن: أ ب ج 1234')).toBeVisible();
  await page.getByRole('button', { name: /^غسيل خارجي/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toBeVisible();

  await openNav(page, 'طابور السيارات');
  await expect(stage('جاهزة').getByText('مدفوعة', { exact: true })).toBeVisible();
  await expect(stage('جاهزة').getByRole('link', { name: 'دفع' })).toHaveCount(0);
  await stage('جاهزة').getByRole('button', { name: 'نقل إلى «سُلّمت»' }).click();
  await expect(stage('سُلّمت').getByText('أ ب ج 1234')).toBeVisible();
  await expectNothingClipped(page, 'board');
});
