import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

test.use({ serviceWorkers: 'block' });

test('M14.4–M14.6: quote -> /q/:token accept -> convert -> reports insights/profitability/schedules @api', async ({ page, context }) => {
  test.slow();
  await signupOwner(page, 'مطعم رواق الختامي', 'restaurant');

  // Open shift so quote conversion can issue an order + invoice
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();

  // 1) Create a quote in /quotes
  await openNav(page, 'عروض الأسعار');
  await expect(page.getByText('لا توجد عروض أسعار بعد.')).toBeVisible();
  await page.getByRole('button', { name: 'إنشاء عرض سعر' }).first().click();
  await page.getByLabel(/اسم العميل/).fill('شركة النور');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByText('Q-0001')).toBeVisible();
  await expectNothingClipped(page, 'quotes list');

  // Grab public_token from /api/v1/quotes
  const token = await page.evaluate(async () => {
    const r = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: { 'X-Riwaq-CSRF': '1' }, credentials: 'same-origin' });
    const { access_token } = (await r.json()) as { access_token: string };
    const qRes = await fetch('/api/v1/quotes', { headers: { Authorization: `Bearer ${access_token}` } });
    const data = (await qRes.json()) as { items: { public_token: string }[] };
    return data.items[0]!.public_token;
  });

  // 2) Guest opens /q/:token and accepts
  const guest = await context.browser()!.newContext();
  try {
    const gPage = await guest.newPage();
    await gPage.goto(`/q/${token}`);
    await expect(gPage.getByRole('heading', { level: 1, name: /Q-0001/ })).toBeVisible();
    await expectNothingClipped(gPage, 'public quote');
    await gPage.getByRole('button', { name: 'قبول العرض' }).click();
    await expect(gPage.getByText('مقبول')).toBeVisible();
  } finally {
    await guest.close();
  }

  // 3) Owner reloads /quotes and converts accepted quote to invoice
  await page.reload();
  await page.getByRole('button', { name: 'تحويل إلى فاتورة' }).click();
  await expect(page.getByText('محوّل إلى فاتورة')).toBeVisible();

  // 4) Open /reports and check insights, profitability, operations, and schedules
  await openNav(page, 'التقارير');
  await page.getByRole('tab', { name: 'لماذا تغيرت المبيعات؟' }).click();
  await expect(page.getByRole('heading', { name: 'لماذا تغيرت المبيعات؟' })).toBeVisible();
  await expectNothingClipped(page, 'reports insights');

  await page.getByRole('tab', { name: 'ربحية المنتجات' }).click();
  await expect(page.getByRole('heading', { name: 'ربحية المنتجات (تقديري)' })).toBeVisible();
  await expectNothingClipped(page, 'reports profitability');

  await page.getByRole('tab', { name: 'جدولة التقارير' }).click();
  await page.getByRole('button', { name: 'إضافة جدولة' }).click();
  await expect(page.getByRole('button', { name: 'تشغيل الآن' }).first()).toBeVisible();
  await page.getByRole('button', { name: 'تشغيل الآن' }).first().click();
  await expect(page.getByRole('status').filter({ hasText: 'تم تشغيل التقرير المجدول.' })).toBeVisible();
  await expectNothingClipped(page, 'reports schedules');
});
