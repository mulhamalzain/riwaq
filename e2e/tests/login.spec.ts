import { execFileSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { settle } from './helpers';

// PRD 13.1 / 18.2 #1 (first part): phone OTP -> onboarding -> home, against the local
// Compose API (vite proxies /api to it). The dev SMS adapter writes codes to the API log.
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '../..');

function randomPhone(): string {
  return `05${Math.floor(10_000_000 + Math.random() * 89_999_999)}`;
}

function readOtp(phone: string): string {
  const logs = execFileSync(
    'docker',
    ['compose', '--env-file', '.env', '-f', 'infra/docker-compose.yml', 'logs', '--since', '2m', 'api'],
    { cwd: ROOT, encoding: 'utf-8' },
  );
  const codes = [...logs.matchAll(new RegExp(`DEV SMS to ${phone}: \\D*(\\d{6})`, 'g'))];
  const code = codes.at(-1)?.[1];
  if (!code) throw new Error(`no OTP in API log for ${phone}`);
  return code;
}

async function loginWithOtp(page: Page, phone: string): Promise<void> {
  await page.goto('/login');
  await settle(page);
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByRole('button', { name: 'أرسل الرمز' }).click();
  await expect(page.getByRole('heading', { name: 'أدخل رمز التحقق' })).toBeVisible();
  await expect.poll(() => readOtp(phone), { timeout: 10_000 }).toMatch(/^\d{6}$/);
  await page.getByLabel('رمز التحقق').fill(readOtp(phone));
  await page.getByRole('button', { name: 'تأكيد' }).click();
}

test('new owner signs up with OTP, sets up a cafe, and lands on home @api', async ({ page }) => {
  const phone = randomPhone();
  await loginWithOtp(page, phone);

  await expect(page.getByRole('heading', { name: 'جهّز نشاطك' })).toBeVisible();
  await page.getByLabel('اسم النشاط').fill('مقهى الاختبار');
  await page.getByLabel('نوع النشاط').selectOption('cafe');
  await page.getByRole('button', { name: 'ابدأ' }).click();

  await expect(page.getByRole('heading', { name: 'أهلًا بك في مقهى الاختبار' })).toBeVisible();
  await expect(page.getByText('دورك: المالك')).toBeVisible();

  // Access token is memory-only: a reload must restore the session from the cookie.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في مقهى الاختبار' })).toBeVisible();

  await page.getByRole('button', { name: 'تسجيل الخروج' }).click();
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
  const wrong = readOtp(phone) === '000000' ? '111111' : '000000';
  await page.getByLabel('رمز التحقق').fill(wrong);
  await page.getByRole('button', { name: 'تأكيد' }).click();
  await expect(page.getByRole('alert')).toHaveText('رمز التحقق غير صحيح.');
});
