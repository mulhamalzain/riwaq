import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import { expect, test } from '@playwright/test';
import { randomPhone, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

function totpFromBase32(secret: string): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = 0;
  let value = 0;
  const bytes: number[] = [];
  for (const ch of secret.toUpperCase().replace(/[^A-Z2-7]/g, '')) {
    value = (value << 5) | alphabet.indexOf(ch);
    bits += 5;
    if (bits >= 8) {
      bytes.push((value >>> (bits - 8)) & 0xff);
      bits -= 8;
    }
  }
  const key = Buffer.from(bytes);
  const counter = Math.floor(Date.now() / 1000 / 30);
  const buf = Buffer.alloc(8);
  buf.writeUInt32BE(Math.floor(counter / 0x100000000), 0);
  buf.writeUInt32BE(counter >>> 0, 4);
  const digest = crypto.createHmac('sha1', key).update(buf).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const code = (digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return String(code).padStart(6, '0');
}

test('M16.4-M16.6 subscription billing, proration, 1-click cancel, announcements & templates @api', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource|403/.test(m.text())) errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));

  const phone = randomPhone();
  await signupOwner(page, 'مقهى الاشتراك', 'cafe');

  await page.goto('/subscription');
  await expect(page.getByRole('heading', { level: 1, name: 'الاشتراك والفواتير' })).toBeVisible();
  await expectNothingClipped(page, '/subscription');

  await page.getByRole('button', { name: 'حفظ وسيلة الدفع' }).click();
  await page.getByRole('button', { name: 'دفع وتجديد الاشتراك' }).click();
  await expect(page.getByText('RWQ-SUB-00001')).toBeVisible();

  await page.getByLabel('الباقة والدورة').selectOption('growth');
  await page.getByRole('button', { name: 'معاينة الفرق بالتناسب' }).click();
  await page.getByRole('button', { name: /تأكيد تغيير الباقة/ }).click();
  await page.getByRole('button', { name: 'إلغاء الاشتراك' }).click();

  // Promote a user to platform_admin and test /admin/announcements + /admin/templates
  await page.goto('/login');
  await page.getByLabel('رقم الجوال').fill(phone);
  await page.getByRole('button', { name: 'أرسل الرمز' }).click();
  await page.waitForTimeout(500);
  const smsRes = await page.request.get(`/api/v1/dev/sms/${phone}`);
  const otp = ((await smsRes.json()) as { message: string }).message.match(/\d{6}/)![0];
  await page.getByLabel('رمز التحقق').fill(otp);
  await page.getByRole('button', { name: 'تأكيد' }).click();
  await page.waitForURL(/onboarding|home/);

  execFileSync(
    'docker',
    ['exec', '-i', 'riwaq-postgres-1', 'sh', '-c', 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
    { input: `update users set is_platform_admin = true where phone = '${phone}';\n`, stdio: 'pipe' },
  );

  await page.goto('/admin');
  await page.getByRole('button', { name: 'إعداد رمز التحقق الثنائي' }).click();
  const secret = (await page.locator('code').innerText()).trim();
  await page.getByLabel('رمز التحقق').fill(totpFromBase32(secret));
  await page.getByRole('button', { name: 'تأكيد والدخول' }).click();
  await expect(page.getByRole('heading', { level: 1, name: /نظرة عامة على المنصة/ })).toBeVisible();

  await page.getByRole('link', { name: 'الإعلانات' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الإعلانات داخل المنتج' })).toBeVisible();
  await expectNothingClipped(page, '/admin/announcements');
  const annTitle = `تحديث المنصة ${Date.now()}`;
  await page.getByLabel('عنوان الإعلان').fill(annTitle);
  await page.getByLabel('نص الإعلان').fill('مزايا جديدة متاحة الآن');
  await page.getByRole('button', { name: 'نشر الإعلان' }).click();
  await expect(page.getByText(annTitle)).toBeVisible();

  await page.getByRole('link', { name: 'القوالب' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'تحرير القوالب' })).toBeVisible();
  await expectNothingClipped(page, '/admin/templates');

  expect(errors).toEqual([]);
});
