import { expect, test } from '@playwright/test';
import { openNav, readOtp, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M13.4–M13.6: Pay at Table from QR, Online Booking (with DB overlap refusal),
// Optional Customer Account OTP, and Delivery/Curbside/Ramadan/PWA.
test.use({ serviceWorkers: 'block' });

test('M13.4–M13.6: pay at table, online booking, customer account, and delivery @api', async ({ page, context }) => {
  test.slow();
  await signupOwner(page, 'مطعم رواق الشامل', 'restaurant');
  const slug = `m13-${Date.now().toString(36)}-${Math.floor(Math.random() * 1000)}`;

  // Configure storefront: slug, bookings enabled, curbside enabled, Ramadan mode + 1 delivery zone.
  await openNav(page, 'المنيو العام');
  await page.getByLabel('رابط المنيو').fill(slug);
  await page.getByLabel('تفعيل الحجز أونلاين').check();
  await page.getByLabel('تفعيل الطلب من السيارة').check();
  await page.getByLabel('تفعيل وضع رمضان').check();
  await page.getByRole('button', { name: 'حفظ الإعدادات' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُفظت إعدادات المنيو العام.' })).toBeVisible();

  await page.getByLabel('اسم المنطقة').fill('حي النرجس');
  await page.getByRole('button', { name: 'إضافة منطقة' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُضيفت منطقة حي النرجس.' })).toBeVisible();
  await expectNothingClipped(page, 'storefront settings full');

  // Open shift & seat table 1 via POS so Pay at Table has an open bill.
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await openNav(page, 'الطاولات');
  await page.getByRole('link', { name: /^طاولة 1/ }).click();
  await page.getByRole('button', { name: /^كباب لحم/ }).click();
  const sendToKitchen = page.getByRole('button', { name: 'إرسال للمطبخ' });
  if (!(await sendToKitchen.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await sendToKitchen.click();
  await expect(page.getByRole('status').filter({ hasText: 'أُرسل الطلب إلى المطبخ.' })).toBeVisible();

  const tablesRes = await page.evaluate(async () => {
    const csrf = { 'X-Riwaq-CSRF': '1' };
    const r = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: csrf, credentials: 'same-origin' });
    const { access_token: token } = (await r.json()) as { access_token: string };
    const res = await fetch('/api/v1/tables', { headers: { Authorization: `Bearer ${token}` } });
    return (await res.json()) as { items: { id: string }[] };
  });
  const tableId = tablesRes.items[0]!.id;

  const guest = await context.browser()!.newContext();
  try {
    const gPage = await guest.newPage();

    // 1) Pay at Table from QR: open menu bound to table -> open bill -> 10% tip -> pay -> receipt.
    await gPage.goto(`/s/${slug}?table=${tableId}`);
    await expect(gPage.getByText('وضع رمضان')).toBeVisible();
    await gPage.getByRole('link', { name: 'عرض الفاتورة والدفع' }).click();
    await expect(gPage.getByRole('heading', { level: 1, name: /طاولة 1/ })).toBeVisible();
    await expectNothingClipped(gPage, 'pay at table');
    await gPage.getByRole('button', { name: '10%' }).click();
    await gPage.getByRole('button', { name: 'ادفع الآن' }).click();
    await expect(gPage.getByRole('heading', { name: 'تم الدفع بنجاح' })).toBeVisible();

    // 2) Online Booking + conflict refusal.
    await gPage.goto(`/s/${slug}/book`);
    await expect(gPage.getByRole('heading', { level: 1, name: /احجز/ })).toBeVisible();
    await expectNothingClipped(gPage, 'book page');
    await gPage.getByLabel('اليوم').selectOption('22');
    await gPage.getByLabel('الشهر').selectOption('12');
    await gPage.getByLabel('السنة').fill('2026');
    await gPage.getByLabel('الاسم').fill('خالد');
    await gPage.getByLabel('رقم الجوال').first().fill('0551112233');
    await gPage.getByRole('button', { name: 'تأكيد الحجز' }).click();
    await expect(gPage.getByRole('heading', { name: 'تم تأكيد حجزك' })).toBeVisible();

    // Second booking at the exact same slot is refused in Arabic.
    await gPage.reload();
    await gPage.getByLabel('اليوم').selectOption('22');
    await gPage.getByLabel('الشهر').selectOption('12');
    await gPage.getByLabel('السنة').fill('2026');
    await gPage.getByLabel('الاسم').fill('أحمد');
    await gPage.getByLabel('رقم الجوال').first().fill('0559998877');
    await gPage.getByRole('button', { name: 'تأكيد الحجز' }).click();
    await expect(gPage.getByRole('alert')).toHaveText('هذا الوقت محجوز. اختر وقتًا آخر.');

    // 3) Customer Account OTP login + add address.
    const custPhone = `055${Math.floor(1000000 + Math.random() * 8999999)}`;
    await gPage.goto(`/s/${slug}/account`);
    await gPage.getByLabel('رقم الجوال').fill(custPhone);
    await gPage.getByRole('button', { name: 'أرسل رمز التحقق' }).click();
    await expect(gPage.getByLabel('رمز التحقق')).toBeVisible();
    await expect.poll(() => readOtp(custPhone), { timeout: 10_000 }).toMatch(/^\d{6}$/);
    await gPage.getByLabel('رمز التحقق').fill(await readOtp(custPhone));
    await gPage.getByLabel('الاسم (عند أول دخول)').fill('نورة');
    await gPage.getByRole('button', { name: 'دخول' }).click();
    await expect(gPage.getByRole('heading', { level: 1, name: 'نورة' })).toBeVisible();
    await expectNothingClipped(gPage, 'customer account');
  } finally {
    await guest.close();
  }
});
