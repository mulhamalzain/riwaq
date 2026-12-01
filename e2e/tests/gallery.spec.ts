import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M7.7f (PRD 9.4): a ready-made screen is added from the gallery, published, and works.
test.use({ serviceWorkers: 'block' });

test('adding «طابور السيارات» from the gallery gives a working board @api', async ({ page }) => {
  test.slow(); // sign-up + designer publish + new screen
  // A business that does not start with this screen (M9.1: a car wash already has it).
  await signupOwner(page, 'عطور المعرض', 'perfume_beauty');
  await openNav(page, 'المصمّم');
  const gallery = page.getByRole('region', { name: 'معرض الشاشات الجاهزة' });
  await gallery.getByText('شاشات أخرى').click();
  await gallery.getByRole('button', { name: 'أضف شاشة طابور السيارات' }).click();

  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText('طابور السيارات');
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();

  await openNav(page, 'طابور السيارات');
  await expect(page.getByRole('heading', { level: 1, name: 'طابور السيارات' })).toBeVisible();
  for (const stage of ['في الانتظار', 'قيد الغسيل', 'جاهزة']) {
    await expect(page.getByRole('main').getByText(stage, { exact: true }).first()).toBeVisible();
  }
});
