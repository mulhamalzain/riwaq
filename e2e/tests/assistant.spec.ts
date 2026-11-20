import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M8.7 (PRD 10.5). The api container runs the deterministic fake provider during e2e
// (scripts/tasks.py test-e2e); no real model is called.
// Two tests stub /ai/propose with page.route; the PWA service worker would otherwise see
// those requests first in WebKit (page.route does not see service-worker traffic).
test.use({ serviceWorkers: 'block' });

async function openAssistant(page: Page) {
  await page.getByRole('button', { name: 'اسأل رِواق' }).click();
  const panel = page.getByRole('dialog', { name: 'مساعد رِواق' });
  await expect(panel).toBeVisible();
  return panel;
}

test('assistant: ask -> preview -> apply -> undo @api', async ({ page }) => {
  test.slow();
  await signupOwner(page, 'مقهى المساعد', 'cafe');
  const panel = await openAssistant(page);
  await expect(panel.getByText(/^المتبقي اليوم: \d+ من \d+$/)).toBeVisible();
  await expect(panel.getByRole('button', { name: 'كم بعت اليوم؟' })).toBeVisible();

  await panel.getByLabel('اكتب طلبك').fill('أخفِ حقل الباركود من المنتجات');
  await panel.getByRole('button', { name: 'إرسال' }).click();
  await expect(panel.getByText('سأقوم بما يلي:')).toBeVisible();
  await expect(panel.getByText('إخفاء الحقل «الباركود» من «منتج».')).toBeVisible();
  await expect(panel.getByText('قبل', { exact: true })).toBeVisible();
  await expect(panel.getByText('بعد', { exact: true })).toBeVisible();

  await panel.getByRole('button', { name: 'تطبيق' }).click();
  const toast = page.getByRole('status').filter({ hasText: 'تم التطبيق' });
  await expect(toast).toBeVisible();
  await expect(toast).toContainText(/يمكنك التراجع خلال/);
  await toast.getByRole('button', { name: 'تراجع' }).click();
  await expect(toast).toHaveCount(0);
});

test('assistant: report answer ends with the source line @api', async ({ page }) => {
  await signupOwner(page, 'مقهى السؤال', 'cafe');
  const panel = await openAssistant(page);
  await panel.getByRole('button', { name: 'كم بعت اليوم؟' }).click();
  await expect(panel.getByText(/^صافي المبيعات اليوم \(/)).toBeVisible();
  await expect(panel.getByText(/^المصدر: تقرير المبيعات اليوم \(/)).toBeVisible();
});

test('assistant: cancel while waiting really stops the request @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الإلغاء', 'cafe');
  let aborted = false;
  await page.route('**/api/v1/ai/propose', async (route) => {
    // Simulate a slow local model: hold the request open until the browser aborts it
    // (a fixed short delay raced the click under full-suite load on WebKit).
    await new Promise((r) => setTimeout(r, 60_000));
    try {
      await route.continue();
    } catch {
      aborted = true;
    }
  });
  page.on('requestfailed', (req) => {
    if (req.url().includes('/ai/propose')) aborted = true;
  });
  const panel = await openAssistant(page);
  await panel.getByLabel('اكتب طلبك').fill('أخفِ حقل الباركود من المنتجات');
  await panel.getByRole('button', { name: 'إرسال' }).click();
  await expect(panel.getByText('جارٍ تجهيز الاقتراح…')).toBeVisible();
  await expect(panel.getByText(/^مرّت /)).toBeVisible();
  // The rest of the app stays usable while waiting: close the panel and come back.
  await panel.getByRole('button', { name: 'إغلاق المساعد' }).click();
  const again = await openAssistant(page);
  await expect(again.getByText('جارٍ تجهيز الاقتراح…')).toBeVisible();
  await again.getByRole('button', { name: 'إلغاء' }).click();
  await expect(again.getByText('أُلغي الطلب.')).toBeVisible();
  await expect.poll(() => aborted).toBe(true);
});

test('assistant: quota, offline and Escape @api', async ({ page, context }) => {
  await signupOwner(page, 'مقهى الحالات', 'cafe');
  const done = 'انتهت تعديلات المساعد لهذا اليوم. تستطيع التعديل يدويًا من المصمّم في أي وقت.';
  // Server-side quota is covered by API tests; here only the panel state is checked.
  await page.route('**/api/v1/ai/propose', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ kind: 'quota', message: done }) }),
  );
  const panel = await openAssistant(page);
  await panel.getByLabel('اكتب طلبك').fill('أضف خانة الملاحظات');
  await panel.getByRole('button', { name: 'إرسال' }).click();
  await expect(panel.getByText(done)).toBeVisible();

  await context.setOffline(true);
  await expect(panel.getByText(/المساعد يحتاج اتصالًا بالإنترنت/)).toBeVisible();
  await expect(panel.getByRole('button', { name: 'إرسال' })).toBeDisabled();
  await context.setOffline(false);

  await panel.getByLabel('اكتب طلبك').press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'اسأل رِواق' })).toBeFocused();
});

test('assistant: bottom sheet on phones, side panel on larger screens @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الشاشات', 'cafe');
  const panel = await openAssistant(page);
  const box = await panel.boundingBox();
  const viewport = page.viewportSize();
  expect(box && viewport).toBeTruthy();
  if (!box || !viewport) return;
  if (viewport.width < 768) {
    expect(Math.round(box.width)).toBe(viewport.width); // full-width sheet
    expect(Math.round(box.y + box.height)).toBe(viewport.height); // anchored to the bottom
  } else {
    expect(box.width).toBeLessThan(viewport.width / 2); // side panel
    expect(Math.round(box.height)).toBe(viewport.height);
  }
});

test('assistant: zero critical or serious axe violations @api', async ({ page }) => {
  await signupOwner(page, 'مقهى الوصول', 'cafe');
  await openAssistant(page);
  const results = await new AxeBuilder({ page }).include('#assistant-panel').analyze();
  const bad = results.violations.filter((v) => v.impact === 'critical' || v.impact === 'serious');
  expect(bad.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
});
