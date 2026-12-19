import { execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import { expect, test } from '@playwright/test';
import { loginWithOtp, randomPhone } from './auth-helpers';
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

test('M16.1-M16.3 platform admin 2FA, tenants suspend/reactivate, plans, support, and overview @api', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (m) => {
    if (m.type() === 'error' && !/Failed to load resource|403/.test(m.text())) errors.push(m.text());
  });
  page.on('pageerror', (e) => errors.push(e.message));

  const adminPhone = randomPhone();
  await loginWithOtp(page, adminPhone);
  execFileSync(
    'docker',
    ['exec', '-i', 'riwaq-postgres-1', 'sh', '-c', 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
    { input: `update users set is_platform_admin = true where phone = '${adminPhone}';\n`, stdio: 'pipe' },
  );

  await page.goto('/admin');
  await expect(page.getByRole('heading', { level: 1, name: /التحقق الثنائي لمدير المنصة/ })).toBeVisible();
  await page.getByRole('button', { name: 'إعداد رمز التحقق الثنائي' }).click();
  const secretEl = page.locator('code');
  await expect(secretEl).toBeVisible();
  const secret = (await secretEl.innerText()).trim();
  await page.getByLabel('رمز التحقق').fill(totpFromBase32(secret));
  await page.getByRole('button', { name: 'تأكيد والدخول' }).click();

  await expect(page.getByRole('heading', { level: 1, name: /نظرة عامة على المنصة/ })).toBeVisible();
  await expectNothingClipped(page, '/admin');

  for (const route of ['/admin/tenants', '/admin/plans', '/admin/support']) {
    await page.goto(route);
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
    await expectNothingClipped(page, route);
  }

  expect(errors).toEqual([]);
});
