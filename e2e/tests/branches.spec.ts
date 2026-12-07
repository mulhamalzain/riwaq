import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M11.11: the owner adds a branch with its address and hours, then can stop it. The last
// working branch cannot be stopped. With two branches, transfers become available.
test.use({ serviceWorkers: 'block' });

test('branches: add with hours, stop, last one stays on @api', async ({ page }) => {
  test.slow(); // sign-up and three saves
  await signupOwner(page, 'بقالة الفروع', 'grocery');
  await openNav(page, 'الفروع');
  await expect(page.getByRole('heading', { level: 1, name: 'الفروع' })).toBeVisible();
  const main = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'الفرع الرئيسي', exact: true }) });
  await expect(main).toContainText('يعمل');

  await page.getByRole('button', { name: 'إضافة فرع' }).click();
  const add = page.getByRole('dialog', { name: 'إضافة فرع' });
  await add.getByLabel('اسم الفرع').fill('فرع الشمال');
  await add.getByLabel('العنوان').fill('حي النرجس');
  await add.getByRole('combobox', { name: 'يفتح الساعة', exact: true }).selectOption('08:00');
  await add.getByRole('combobox', { name: 'يغلق الساعة', exact: true }).selectOption('23:30');
  await add.getByRole('button', { name: 'حفظ' }).click();
  await expect(add).toHaveCount(0);
  const north = page.getByRole('listitem').filter({ has: page.getByRole('heading', { name: 'فرع الشمال', exact: true }) });
  await expect(north).toContainText('من 8:00 ص إلى 11:30 م');
  await expect(north).toContainText('حي النرجس');
  await expectNothingClipped(page, 'الفروع');

  await north.getByRole('button', { name: 'تعديل فرع الشمال' }).click();
  const edit = page.getByRole('dialog', { name: 'تعديل فرع الشمال' });
  await edit.getByLabel('الفرع يعمل').uncheck();
  await edit.getByRole('button', { name: 'حفظ' }).click();
  await expect(edit).toHaveCount(0);
  await expect(north).toContainText('متوقف');

  await main.getByRole('button', { name: 'تعديل الفرع الرئيسي' }).click();
  const last = page.getByRole('dialog', { name: 'تعديل الفرع الرئيسي' });
  await last.getByLabel('الفرع يعمل').uncheck();
  await last.getByRole('button', { name: 'حفظ' }).click();
  await expect(last.getByText('لا يمكن إيقاف آخر فرع يعمل.')).toBeVisible();
  await last.getByRole('button', { name: 'إلغاء' }).click();

  await north.getByRole('button', { name: 'تعديل فرع الشمال' }).click();
  await page.getByRole('dialog', { name: 'تعديل فرع الشمال' }).getByLabel('الفرع يعمل').check();
  await page.getByRole('dialog', { name: 'تعديل فرع الشمال' }).getByRole('button', { name: 'حفظ' }).click();
  await openNav(page, 'المخزون');
  await expect(page.getByRole('link', { name: 'التحويل بين الفروع' })).toBeVisible();
});
