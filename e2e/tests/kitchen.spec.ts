import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 6, second part (M10.2): the kitchen screen in a second tab hears about a new
// order at once (no reload), then «بدأ التحضير» → «جاهز» → «قُدّم».
test.use({ serviceWorkers: 'block' });

test('kitchen screen in a second tab gets the order live @api', async ({ page, context }) => {
  test.slow(); // sign-up, shift, two tabs
  await signupOwner(page, 'مطعم المطبخ', 'restaurant');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();

  const kitchen = await context.newPage();
  await kitchen.goto('/kitchen');
  await expect(kitchen.getByRole('heading', { name: 'شاشة المطبخ' })).toBeVisible();
  await expect(kitchen.getByText('لا توجد طلبات للتحضير الآن.')).toBeVisible();

  await openNav(page, 'الطاولات');
  await page.getByRole('link', { name: /^طاولة 3/ }).click();
  await page.getByRole('button', { name: /^كباب لحم/ }).click();
  const send = page.getByRole('button', { name: 'إرسال للمطبخ' });
  if (!(await send.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await send.click();

  // Live: well under the 15 s safety timer, so only the stream can make it in time.
  const card = kitchen.getByRole('listitem').filter({ hasText: 'طلب 1 · طاولة 3' });
  await expect(card).toContainText('1 × كباب لحم', { timeout: 5_000 });
  await card.getByRole('button', { name: 'بدأ التحضير' }).click();
  await expect(card).toContainText('قيد التحضير');
  await card.getByRole('button', { name: 'جاهز' }).click();
  await expect(card.getByRole('button', { name: 'قُدّم' })).toBeVisible();
  await expectNothingClipped(kitchen, 'kitchen');
  await card.getByRole('button', { name: 'قُدّم' }).click();
  await expect(kitchen.getByText('لا توجد طلبات للتحضير الآن.')).toBeVisible();
});
