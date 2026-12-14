import { expect, test, type Page } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M12.b (PRD 10, update_loyalty_rule): the assistant turns a sentence into a stamp card:
// preview from the server's template -> «تطبيق» -> the card is on «الولاء» -> «تراجع» stops it.
// The api container runs the deterministic fake provider during e2e.
test.use({ serviceWorkers: 'block' });

async function openAssistant(page: Page) {
  await page.getByRole('button', { name: 'اسأل رِواق' }).click();
  const panel = page.getByRole('dialog', { name: 'مساعد رِواق' });
  await expect(panel).toBeVisible();
  return panel;
}

test('assistant: a stamp card from one sentence, apply then undo @api', async ({ page }) => {
  test.slow(); // sign-up, assistant, loyalty screen twice
  await signupOwner(page, 'مقهى ولاء المساعد', 'cafe');
  const panel = await openAssistant(page);
  await panel.getByLabel('اكتب طلبك').fill('فعّل الولاء: كل 6 لاتيه والسابع مجانًا');
  await panel.getByRole('button', { name: 'إرسال' }).click();
  await expect(panel.getByText('إضافة بطاقة أختام: كل 6 من «لاتيه» والتالي مجانًا.')).toBeVisible();
  await panel.getByRole('button', { name: 'تطبيق' }).click();
  const toast = page.getByRole('status').filter({ hasText: 'تم التطبيق' });
  await expect(toast).toBeVisible();
  // Owner batch 2026-12-15: Escape closes it on every device (also phones), even though the
  // preview's buttons are gone, and focus goes back to the button that opened it.
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'اسأل رِواق' })).toBeFocused();

  await openNav(page, 'الولاء');
  const card = page.getByRole('listitem').filter({ hasText: 'كل 6 من «لاتيه» والتالي مجانًا' });
  await expect(card).toContainText('تعمل');
  await toast.getByRole('button', { name: 'تراجع' }).click();
  await expect(toast).toHaveCount(0);
  await expect(card).toContainText('متوقفة');
});
