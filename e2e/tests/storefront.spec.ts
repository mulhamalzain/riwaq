import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M13.1–M13.3 (PRD 13.7, 13.3, 18.2 path 18):
// «المنيو العام: طلب استلام ← قبول من الطلبات ← تتبع الحالة»
test.use({ serviceWorkers: 'block' });

test('path 18: public menu pickup order -> merchant accepts and marks ready -> guest tracks @api', async ({ page, context }) => {
  test.slow(); // sign-up, storefront settings, guest order, merchant accept/ready, tracking
  await signupOwner(page, 'مقهى المنيو العام', 'cafe');
  await openNav(page, 'المنيو العام');
  await expect(page.getByRole('heading', { level: 1, name: 'المنيو العام' })).toBeVisible();
  await expectNothingClipped(page, 'storefront settings');

  const slug = `e2e-menu-${Date.now().toString(36)}-${Math.floor(Math.random() * 1000)}`;
  await page.getByLabel('رابط المنيو').fill(slug);
  await page.getByRole('button', { name: 'حفظ الإعدادات' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظت إعدادات المنيو العام.' })).toBeVisible();

  // Guest opens the public menu in a fresh anonymous context (no login).
  const guest = await context.browser()!.newContext();
  try {
    const gPage = await guest.newPage();
    await gPage.goto(`/s/${slug}`);
    await expect(gPage.getByRole('heading', { level: 1, name: 'مقهى المنيو العام' })).toBeVisible();
    await expect(gPage.getByText('مفتوح الآن')).toBeVisible();
    await expectNothingClipped(gPage, 'public menu');

    await gPage.getByLabel('بحث في المنيو').fill('لاتيه');
    await gPage.getByRole('button', { name: 'إضافة لاتيه' }).click();
    const detail = gPage.getByRole('dialog', { name: 'لاتيه' });
    await detail.getByLabel('ملاحظات على الصنف').fill('بدون سكر');
    await detail.getByRole('button', { name: 'أضف إلى السلة' }).click();

    await gPage.getByRole('button', { name: /عرض السلة/ }).click();
    const cart = gPage.getByRole('dialog', { name: 'سلة الطلب' });
    await cart.getByLabel('الاسم').fill('سعد');
    await cart.getByLabel('رقم الجوال').fill('0551234567');
    await cart.getByRole('button', { name: 'إرسال الطلب' }).click();

    await expect(gPage.getByRole('heading', { level: 1, name: 'تتبع الطلب رقم 1' })).toBeVisible();
    await expect(gPage.getByText('جديد')).toBeVisible();
    await expectNothingClipped(gPage, 'track order');

    // Merchant accepts and marks the order ready.
    await openNav(page, 'الطلبات');
    await expect(page.getByRole('heading', { level: 1, name: 'الطلبات' })).toBeVisible();
    await expect(page.getByText('طلب رقم 1')).toBeVisible();
    await expectNothingClipped(page, 'online orders');

    await page.getByRole('button', { name: 'قبول الطلب' }).click();
    await expect(page.getByRole('status').filter({ hasText: 'قُبل الطلب رقم 1.' })).toBeVisible();
    await page.getByRole('button', { name: 'بدء التجهيز' }).click();
    await page.getByRole('button', { name: 'جاهز للاستلام' }).click();
    await expect(page.getByText('جاهز', { exact: true })).toBeVisible();

    // Guest tracking updates to «جاهز».
    await gPage.reload();
    await expect(gPage.getByText('جاهز', { exact: true })).toBeVisible();
  } finally {
    await guest.close();
  }
});
