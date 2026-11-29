import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// UX-1.1: a new owner can add, sell, edit, delete and restore products and customers.
test.use({ serviceWorkers: 'block' });

const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAgUlEQVR4nNXOMREAIBDAsFIDWGPGvxBE/MA1CrL2PZRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMT5OzD1AB+OATm0RQhuAAAAAElFTkSuQmCC',
  'base64',
);

test('sign up, add a product from the empty cashier, sell it, see the receipt @api', async ({ page }) => {
  test.slow(); // sign-up + two forms + shift + sale + edit + delete
  await signupOwner(page, 'متجر البداية', 'other');

  await openNav(page, 'الكاشير');
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('link', { name: 'إضافة منتج' }).click();

  // Required fields answer in Arabic, next to the field.
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByText('هذا الحقل مطلوب.').first()).toBeVisible();
  await page.getByLabel('اسم المنتج').fill('حقيبة قماش');
  await page.getByLabel('السعر').fill('45');
  await page.getByLabel('الفئة').fill('حقائب');
  await page.getByLabel('اختر صورة').setInputFiles({ name: 'bag.png', mimeType: 'image/png', buffer: PNG });
  await expect(page.getByRole('img', { name: 'صورة الصورة' })).toBeVisible();
  await expect(page.getByText(/رابط|وحدة/)).toHaveCount(0); // nothing unbuilt is mentioned
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'المنتجات' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'حقيبة قماش' })).toBeVisible();

  await openNav(page, 'الكاشير');
  await page.getByRole('button', { name: /^حقيبة قماش/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt')).toContainText('حقيبة قماش');
  await expect(page.locator('article.receipt')).toContainText('45.00');

  await openNav(page, 'المنتجات');
  await page.getByRole('link', { name: 'حقيبة قماش' }).click();
  await expect(page.getByLabel('اسم المنتج')).toHaveValue('حقيبة قماش');
  await page.getByLabel('السعر').fill('50');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('cell', { name: /50\.00/ })).toBeVisible();

  await page.getByRole('link', { name: 'حقيبة قماش' }).click();
  await page.getByRole('button', { name: 'حذف', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'حذف', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: 'حُذف' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'حقيبة قماش' })).toHaveCount(0);
  await page.getByRole('button', { name: 'تراجع' }).click();
  await expect(page.getByRole('link', { name: 'حقيبة قماش' })).toBeVisible();

  await openNav(page, 'الفواتير');
  await expect(page.getByRole('cell', { name: '000001' })).toBeVisible();
});

test('customers: add from the empty screen and edit @api', async ({ page }) => {
  test.slow();
  await signupOwner(page, 'متجر العملاء', 'other');
  await openNav(page, 'العملاء');
  await page.getByRole('main').getByRole('link', { name: 'إضافة عميل' }).first().click();
  await page.getByLabel('اسم العميل').fill('سارة');
  await page.getByLabel('رقم الجوال').fill('12');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByText(/صيغة رقم الجوال/)).toBeVisible();
  await page.getByLabel('رقم الجوال').fill('0512345678');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await page.getByRole('link', { name: 'سارة' }).click();
  await page.getByLabel('اسم العميل').fill('سارة محمد');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await expect(page.getByRole('link', { name: 'سارة محمد' })).toBeVisible();
});
