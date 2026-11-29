import { expect, test } from '@playwright/test';
import { settle } from './helpers';
import { loginWithOtp, randomPhone, readOtp, chooseBusinessType } from './auth-helpers';

// PRD 13.1 / 18.2 #1 (first part): phone OTP -> onboarding -> home, against the local
// Compose API (vite proxies /api to it).
test('new owner signs up with OTP, sets up a cafe, and lands on home @api', async ({ page }) => {
  const phone = randomPhone();
  await loginWithOtp(page, phone);

  await expect(page.getByRole('heading', { name: 'جهّز نشاطك' })).toBeVisible();
  await page.getByLabel('اسم النشاط').fill('مقهى الاختبار');
  await chooseBusinessType(page, 'cafe');
  await page.getByRole('button', { name: 'ابدأ' }).click();

  await expect(page.getByRole('heading', { name: 'أهلًا بك في مقهى الاختبار' })).toBeVisible();
  await expect(page.getByText('دورك: المالك')).toBeVisible();

  // Access token is memory-only: a reload must restore the session from the cookie.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في مقهى الاختبار' })).toBeVisible();

  await page.getByRole('button', { name: /^محلاتك/ }).click();
  await page.getByRole('menuitem', { name: 'تسجيل الخروج' }).click();
  await expect(page.getByRole('heading', { name: 'تسجيل الدخول' })).toBeVisible();
  await page.goto('/home');
  await expect(page.getByRole('heading', { name: 'تسجيل الدخول' })).toBeVisible();
});

test('wrong code shows the Arabic server message @api', async ({ page }) => {
  const phone = randomPhone();
  await page.goto('/login');
  await settle(page);
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByRole('button', { name: 'أرسل الرمز' }).click();
  await expect.poll(() => readOtp(phone), { timeout: 10_000 }).toMatch(/^\d{6}$/);
  const wrong = (await readOtp(phone)) === '000000' ? '111111' : '000000';
  await page.getByLabel('رمز التحقق').fill(wrong);
  await page.getByRole('button', { name: 'تأكيد' }).click();
  await expect(page.getByRole('alert')).toHaveText('رمز التحقق غير صحيح.');
});
