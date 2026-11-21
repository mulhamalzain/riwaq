import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M7.7f (PRD 9.4): a ready-made screen is added from the gallery, published, and works.
test.use({ serviceWorkers: 'block' });

test('adding «طابور السيارات» from the gallery gives a working board @api', async ({ page }) => {
  test.slow(); // sign-up + designer publish + new screen
  await signupOwner(page, 'مغسلة المعرض', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await nav.getByRole('link', { name: 'المصمّم' }).click();
  const gallery = page.getByRole('region', { name: 'معرض الشاشات الجاهزة' });
  await gallery.getByRole('button', { name: 'أضف شاشة طابور السيارات' }).click();

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('طابور السيارات');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  await nav.getByRole('link', { name: 'طابور السيارات' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'طابور السيارات' })).toBeVisible();
  for (const stage of ['في الانتظار', 'قيد الغسيل', 'جاهزة']) {
    await expect(page.getByRole('main').getByText(stage, { exact: true }).first()).toBeVisible();
  }
});
