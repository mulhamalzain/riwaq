import { expect, test } from '@playwright/test';
import { loginWithOtp, openNav, randomPhone, signupOwner } from './auth-helpers';

// PRD 18.2 #13 / 15.1: 20 sales without internet -> reconnect -> each sale arrives exactly
// once (idempotency keys), totals and counts match.
test('path 13: 20 offline sales sync once each after reconnecting @api', async ({ page, context }) => {
  // PRD path 13 requires 20 sales (~80 interactions). Measured: passes in Chromium within 30s,
  // WebKit needs ~60s for the same steps (passes with more time); this test only gets 3x.
  test.slow();
  await signupOwner(page, 'مقهى بلا إنترنت', 'cafe');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  const status = page.getByRole('status', { name: 'حالة الاتصال' });
  await expect(status).toContainText('متصل');

  await context.setOffline(true);
  await expect(status).toContainText('بدون إنترنت');
  const started = Date.now();
  for (let i = 0; i < 20; i++) {
    await page.getByRole('button', { name: /^ماء/ }).click();
    await page.getByRole('button', { name: 'دفع', exact: true }).click();
    await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
    await expect(page.getByRole('heading', { name: 'تعذّر الاتصال. سنحفظ العملية ونرسلها عند عودة الإنترنت.' })).toBeVisible();
    await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  }
  test.info().annotations.push({ type: 'offline-20-sales-ms', description: String(Date.now() - started) });
  await expect(status).toContainText('بدون إنترنت — 20 عملية بانتظار الإرسال');

  await context.setOffline(false);
  await expect(status).toContainText('متصل', { timeout: 20_000 });
  await expect(status).not.toContainText('بانتظار الإرسال');

  // Exactly 20 sales arrived (no duplicates, none lost), for 20 x 2.00 = 40.00.
  await page.getByRole('link', { name: 'إغلاق الصندوق' }).click();
  await expect(page.getByRole('heading', { name: 'إغلاق الصندوق' })).toBeVisible();
  await page.getByRole('button', { name: 'إغلاق الصندوق' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'إغلاق الصندوق' }).click();
  const report = page.getByRole('heading', { name: 'تقرير الوردية' }).locator('..');
  await expect(report.getByText('عدد المبيعات').locator('..')).toContainText('20');
  await expect(report).toContainText('40.00');
});

// Owner rule 2026-12-14: a sale with a discount code (or a gift card) is never kept for later:
// the server could refuse it after the customer paid. The till says why and keeps the cart.
test('a discount code needs the internet: nothing is queued @api', async ({ page, context }) => {
  test.slow(); // sign-up, code, shift, sale
  await signupOwner(page, 'مقهى الرمز بلا اتصال', 'cafe');
  await openNav(page, 'الولاء');
  await page.getByRole('button', { name: 'إضافة رمز خصم' }).click();
  const dialog = page.getByRole('dialog', { name: 'إضافة رمز خصم' });
  await dialog.getByLabel('الرمز').fill('TEN');
  await dialog.getByLabel('النسبة المئوية').fill('10');
  await dialog.getByRole('button', { name: 'إضافة', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُضيف الرمز TEN.' })).toBeVisible();

  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  await page.getByRole('button', { name: 'بطاقة هدية أو رمز خصم' }).click();
  await page.getByLabel('رمز الخصم').fill('TEN');
  await page.getByRole('button', { name: 'تطبيق الرمز' }).click();
  await expect(page.getByText('خصم الرمز TEN')).toBeVisible();

  const status = page.getByRole('status', { name: 'حالة الاتصال' });
  await context.setOffline(true);
  await expect(status).toContainText('بدون إنترنت');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'بطاقات الهدايا ورموز الخصم تحتاج اتصالًا بالإنترنت' })).toBeVisible();
  await expect(status).not.toContainText('بانتظار الإرسال');

  await context.setOffline(false);
  await expect(status).toContainText('متصل');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('لاتيه');
});

// M12.14 / M12.12 (owner decision 2026-12-16, «يحتاج مديرًا»): a cashier without
// pos.offline_promotions cannot queue an offline sale carrying an hours promotion;
// the till shows the Arabic message and keeps the cart, while the owner/manager can.
test('an hours promotion offline needs a manager: cashier refused, owner queues and syncs @api', async ({ page, context, browser }) => {
  test.slow(); // owner setup, cashier offline refusal, owner offline queue + sync
  await signupOwner(page, 'مقهى عروض بلا اتصال', 'cafe');
  const cashierPhone = randomPhone();
  const riyadhHour = Number(
    new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Riyadh', hour: '2-digit', hourCycle: 'h23' }).format(new Date()),
  );
  const pad = (h: number) => `${String((h + 24) % 24).padStart(2, '0')}:00`;
  const startTime = pad(riyadhHour - 1);
  const endTime = pad(riyadhHour + 2);

  const setup = await page.evaluate(
    async ({ phone, start, end }) => {
      const csrf = { 'X-Riwaq-CSRF': '1' };
      const refresh = await fetch('/api/v1/auth/refresh', { method: 'POST', headers: csrf, credentials: 'same-origin' });
      const { access_token: token } = (await refresh.json()) as { access_token: string };
      const headers = { ...csrf, 'Content-Type': 'application/json', Authorization: `Bearer ${token}` };
      const promo = await fetch('/api/v1/promotions', {
        method: 'POST',
        headers,
        credentials: 'same-origin',
        body: JSON.stringify({ name: 'ساعة القهوة', kind: 'percent', value: 20, start_time: start, end_time: end }),
      });
      const staff = await fetch('/api/v1/staff', {
        method: 'POST',
        headers,
        credentials: 'same-origin',
        body: JSON.stringify({ phone, display_name: 'كاشير الفترة', role_key: 'cashier' }),
      });
      return { promo: promo.status, staff: staff.status };
    },
    { phone: cashierPhone, start: startTime, end: endTime },
  );
  expect(setup).toEqual({ promo: 201, staff: 201 });

  const cashierCtx = await browser.newContext();
  try {
    const cashierPage = await cashierCtx.newPage();
    await loginWithOtp(cashierPage, cashierPhone);
    await openNav(cashierPage, 'الكاشير');
    await cashierPage.getByLabel('المبلغ الافتتاحي').fill('0');
    await cashierPage.getByRole('button', { name: 'فتح الصندوق' }).click();
    await cashierPage.getByRole('button', { name: /^لاتيه/ }).click();
    const cart = cashierPage.getByRole('region', { name: 'السلة' });
    if (!(await cart.isVisible())) await cashierPage.getByRole('button', { name: /عرض السلة/ }).click();
    await expect(cart.getByText('عرض «ساعة القهوة»: خصم')).toBeVisible();
    await cashierPage.getByRole('button', { name: 'دفع', exact: true }).last().click();

    const cashierStatus = cashierPage.getByRole('status', { name: 'حالة الاتصال' });
    await cashierCtx.setOffline(true);
    await expect(cashierStatus).toContainText('بدون إنترنت');
    await cashierPage.getByRole('button', { name: 'تأكيد الدفع' }).click();
    await expect(
      cashierPage.getByRole('alert').filter({ hasText: 'عروض الساعات في البيع بلا اتصال تحتاج مديرًا.' }),
    ).toBeVisible();
    await expect(cashierStatus).not.toContainText('بانتظار الإرسال');
  } finally {
    await cashierCtx.close();
  }

  await openNav(page, 'الكاشير');
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  const ownerStatus = page.getByRole('status', { name: 'حالة الاتصال' });
  await context.setOffline(true);
  await expect(ownerStatus).toContainText('بدون إنترنت');
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(
    page.getByRole('heading', { name: 'تعذّر الاتصال. سنحفظ العملية ونرسلها عند عودة الإنترنت.' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'بيعة جديدة' }).click();
  await expect(ownerStatus).toContainText('عملية واحدة بانتظار الإرسال');

  await context.setOffline(false);
  await expect(ownerStatus).toContainText('متصل', { timeout: 20_000 });
  await expect(ownerStatus).not.toContainText('بانتظار الإرسال');
});
