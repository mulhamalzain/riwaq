import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M7.7c (PRD 9.4): public menu colour with a contrast check, and section order. Saved in the
// config now; the public menu itself (M13) will use them.
test.use({ serviceWorkers: 'block' });

test('designer menu colour is checked for contrast and published @api', async ({ page }) => {
  test.slow(); // sign-up + designer publish
  await signupOwner(page, 'مقهى الألوان', 'cafe');
  await openNav(page, 'المصمّم');
  await page.goto('/designer?tab=menu'); // no tab until the public menu exists (M13)
  const panel = page.getByRole('region', { name: 'المنيو العام' });
  await expect(panel.getByRole('status')).toContainText('النص واضح على هذا اللون');

  await panel.getByLabel('لون المحل').fill('#f5d90a');
  await expect(panel.getByRole('status')).toContainText('سيظهر بدرجة أغمق');
  await expect(panel.getByText(/#[0-9A-F]{6}/i)).toHaveCount(0); // no technical colour codes (UX-1.7)
  await panel.getByRole('button', { name: 'تحريك الحلا للأعلى' }).click();
  await expect(panel.getByRole('listitem').nth(1)).toHaveText(/الحلا/);

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('تعديل ألوان المنيو وترتيبه');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();
});
