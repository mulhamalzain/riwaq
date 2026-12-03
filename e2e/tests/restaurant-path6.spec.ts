import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 6 (M10.4): «مطعم»: order on a table → kitchen screen (live, second tab) → ready →
// split the bill → payment. One person pays their dish, the rest is split equally by two.
test.use({ serviceWorkers: 'block' });

test('path 6: table order, kitchen, split bill, table free again @api', async ({ page, context }) => {
  test.slow(); // sign-up, shift, kitchen tab, two payments
  await signupOwner(page, 'مطعم المسار', 'restaurant');
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  const kitchen = await context.newPage();
  await kitchen.goto('/kitchen');
  await expect(kitchen.getByText('لا توجد طلبات للتحضير الآن.')).toBeVisible();

  await openNav(page, 'الطاولات');
  await page.getByRole('link', { name: /^طاولة 5/ }).click();
  for (const dish of ['كباب لحم', 'مندي لحم', 'حمص']) await page.getByRole('button', { name: new RegExp(`^${dish}`) }).click();
  const send = page.getByRole('button', { name: 'إرسال للمطبخ' });
  if (!(await send.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await send.click();

  const card = kitchen.getByRole('listitem').filter({ hasText: 'طاولة 5' });
  await card.getByRole('button', { name: 'بدأ التحضير' }).click({ timeout: 5_000 });
  await card.getByRole('button', { name: 'جاهز' }).click();

  // First person pays their kebab only.
  const ordered = page.getByRole('region', { name: 'طلبات الطاولة' });
  await ordered.getByRole('button', { name: 'دفع الحساب' }).click();
  const split = page.getByRole('region', { name: 'دفع الحساب' });
  await split.getByRole('radio', { name: 'بالأصناف' }).check();
  await split.getByRole('checkbox', { name: /كباب لحم/ }).check();
  await expect(split).toContainText('32.00');
  await split.getByRole('button', { name: 'متابعة الدفع' }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('كباب لحم');
  await expect(page.locator('article.receipt')).not.toContainText('مندي لحم');
  await page.getByRole('button', { name: 'بيعة جديدة' }).click();

  // The rest, split equally by two people.
  await ordered.getByRole('button', { name: 'دفع الحساب' }).click();
  await split.getByRole('radio', { name: 'بالتساوي' }).check();
  await split.getByLabel('عدد الأشخاص').fill('2');
  await expect(split).toContainText('27.50'); // (45 + 10) / 2
  await expectNothingClipped(page, 'split bill');
  await split.getByRole('button', { name: 'متابعة الدفع' }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('مندي لحم');
  await expect(page.locator('article.receipt')).toContainText('55.00');

  await openNav(page, 'الطاولات');
  await expect(page.getByRole('link', { name: /^طاولة 5/ })).toContainText('متاحة');
});
