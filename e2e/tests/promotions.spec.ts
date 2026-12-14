import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M12.a (PRD 13.2 «العروض التلقائية»): the owner adds a promotion on «الولاء»; the cashier never
// types anything: the cart shows it on the line and the sale is charged the discounted total.
// Then the assistant makes one from a sentence: preview -> «تطبيق» -> «تراجع» removes it.
// The api container runs the deterministic fake provider during e2e.
test.use({ serviceWorkers: 'block' });

async function openTill(page: Page): Promise<void> {
  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('0');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'الكاشير' })).toBeVisible();
}

test('an automatic promotion: added by the owner, applied by the till by itself @api', async ({ page }) => {
  test.slow(); // sign-up, promotion, shift, sale, back to the list
  await signupOwner(page, 'مقهى العروض', 'cafe');
  await openNav(page, 'الولاء');
  await page.getByRole('button', { name: 'إضافة عرض' }).click();
  const dialog = page.getByRole('dialog', { name: 'إضافة عرض' });
  await dialog.getByLabel('اسم العرض').fill('خصم اللاتيه');
  await dialog.getByLabel('النسبة المئوية').fill('20');
  await dialog.getByLabel('يشمل').selectOption({ label: 'لاتيه' });
  await dialog.getByRole('button', { name: 'إضافة', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُضيف العرض «خصم اللاتيه».' })).toBeVisible();
  const row = page.getByRole('listitem').filter({ hasText: 'خصم اللاتيه' });
  await expect(row).toContainText('على لاتيه');
  await expectNothingClipped(page);

  await openTill(page);
  for (let i = 0; i < 2; i += 1) await page.getByRole('button', { name: /^لاتيه/ }).click();
  // 2 x 16.00 = 32.00, 20% off = 6.40, total 25.60.
  const cart = page.getByRole('region', { name: 'السلة' });
  if (!(await cart.isVisible())) await page.getByRole('button', { name: /عرض السلة/ }).click();
  await expect(cart.getByText('عرض «خصم اللاتيه»: خصم')).toBeVisible();
  await expect(cart).toContainText('6.40');
  await expect(cart).toContainText('25.60');
  await page.getByRole('button', { name: 'دفع', exact: true }).last().click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('25.60');

  await openNav(page, 'الولاء');
  await expect(row).toContainText('استُخدم مرة واحدة');
  await row.getByRole('button', { name: 'إيقاف' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'أُوقف العرض «خصم اللاتيه».' })).toBeVisible();
  await expect(row).toContainText('موقوف');
});

test('assistant: a promotion from one sentence, apply then undo @api', async ({ page }) => {
  test.slow(); // sign-up, assistant, loyalty screen
  await signupOwner(page, 'مقهى عروض المساعد', 'cafe');
  await page.getByRole('button', { name: 'اسأل رِواق' }).click();
  const panel = page.getByRole('dialog', { name: 'مساعد رِواق' });
  await panel.getByLabel('اكتب طلبك').fill('خصم 20% على لاتيه من 15:00 إلى 17:00');
  await panel.getByRole('button', { name: 'إرسال' }).click();
  await expect(panel.getByText('إضافة عرض تلقائي «خصم لاتيه»: خصم 20٪ على «لاتيه» من 15:00 إلى 17:00.')).toBeVisible();
  await panel.getByRole('button', { name: 'تطبيق' }).click();
  const toast = page.getByRole('status').filter({ hasText: 'تم التطبيق' });
  await expect(toast).toBeVisible();
  await panel.getByRole('button', { name: 'إغلاق المساعد' }).click();

  await openNav(page, 'الولاء');
  const row = page.getByRole('listitem').filter({ hasText: 'خصم لاتيه' });
  await expect(row).toContainText('15:00 – 17:00');
  await toast.getByRole('button', { name: 'تراجع' }).click();
  await expect(toast).toHaveCount(0);
  await expect(row).toHaveCount(0);
});
