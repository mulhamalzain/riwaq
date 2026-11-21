import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M7.7a (PRD 9.4): the owner shapes the cashier in the designer; after «نشر» the cashier follows.
test.use({ serviceWorkers: 'block' });

test('designer cashier settings: card size, payment methods and category order @api', async ({ page }) => {
  test.slow(); // sign-up + designer publish + shift + checkout
  await signupOwner(page, 'مقهى الترتيب', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await nav.getByRole('link', { name: 'المصمّم' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'المصمّم' })).toBeVisible();

  const panel = page.getByRole('region', { name: 'الكاشير' });
  await panel.getByRole('radio', { name: 'كبير' }).click();
  await expect(panel.getByRole('radio', { name: 'كبير' })).toBeChecked();
  await panel.getByRole('checkbox', { name: 'تحويل' }).uncheck();
  await panel.getByRole('button', { name: 'تحريك الحلا للأعلى' }).click();
  await panel.getByRole('button', { name: 'تحريك الحلا للأعلى' }).click();
  await expect(panel.getByRole('listitem').first()).toHaveText(/الحلا/);

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('تعديل إعدادات الكاشير');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  await nav.getByRole('link', { name: 'الكاشير' }).click();
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  const chips = page.getByRole('group', { name: 'بحث عن منتج' }).getByRole('button');
  await expect(chips).toHaveText(['الكل', 'الحلا', 'المشروبات الحارة', 'المشروبات الباردة', 'المخبوزات']);
  await expect(page.locator('ul[data-card-size="large"]')).toBeVisible();

  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  const methods = page.getByRole('radiogroup', { name: 'طريقة الدفع' }).getByRole('radio');
  await expect(methods).toHaveText(['نقدًا', 'مدى أو بطاقة']);
});
