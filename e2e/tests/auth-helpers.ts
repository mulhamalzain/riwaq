import { expect, type Page } from '@playwright/test';
import { settle } from './helpers';

// Local Compose stack only: OTP codes come from the API's dev SMS inbox.
const API = process.env.E2E_API_URL ?? 'http://127.0.0.1:8000';

export function randomPhone(): string {
  return `05${Math.floor(10_000_000 + Math.random() * 89_999_999)}`;
}

/** Reads the OTP from the API's development-only SMS inbox (404 in any other env). */
export async function readOtp(phone: string): Promise<string> {
  const res = await fetch(`${API}/api/v1/dev/sms/${phone}`);
  if (!res.ok) return '';
  const body = (await res.json()) as { message: string };
  return body.message.match(/\d{6}/)?.[0] ?? '';
}

export async function loginWithOtp(page: Page, phone: string): Promise<void> {
  await page.goto('/login');
  await settle(page);
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByRole('button', { name: 'أرسل الرمز' }).click();
  await expect(page.getByRole('heading', { name: 'أدخل رمز التحقق' })).toBeVisible();
  await expect.poll(() => readOtp(phone), { timeout: 10_000 }).toMatch(/^\d{6}$/);
  await page.getByLabel('رمز التحقق').fill(await readOtp(phone));
  await page.getByRole('button', { name: 'تأكيد' }).click();
}


/** Fresh owner of a new tenant of the given business type, landed on /home. */
export async function signupOwner(page: Page, shopName: string, businessType: string): Promise<void> {
  await loginWithOtp(page, randomPhone());
  await expect(page.getByRole('heading', { name: 'جهّز نشاطك' })).toBeVisible();
  await page.getByLabel('اسم النشاط').fill(shopName);
  await page.getByLabel('نوع النشاط').selectOption(businessType);
  await page.getByRole('button', { name: 'ابدأ' }).click();
  await expect(page.getByRole('heading', { name: `أهلًا بك في ${shopName}` })).toBeVisible();
}
