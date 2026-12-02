import { expect, test } from '@playwright/test';
import { openDesignerTab, openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// M9.7 (PRD 11.4): a car wash adds a barber corner. «تغيير نوع النشاط» -> preview of the
// difference -> «دمج» keeps the car queue and adds the chair bookings. Data is never deleted.
test.use({ serviceWorkers: 'block' });

test('change the business type: preview, merge, both screens stay @api', async ({ page }) => {
  test.slow(); // sign-up, designer, publish
  await signupOwner(page, 'مغسلة وحلاقة', 'car_wash');
  await openDesignerTab(page, 'متقدم');
  const change = page.getByRole('region', { name: 'تغيير نوع النشاط' });
  await change.getByLabel('ابحث عن نشاطك').fill('حلاق');
  await change.getByText('حلاق رجالي', { exact: true }).click();
  await change.getByRole('radio', { name: /^دمج/ }).check();
  await change.getByRole('button', { name: 'معاينة الفرق' }).click();
  await expect(change.getByRole('list', { name: 'الفرق' })).toContainText('حجز');
  await expect(change).toContainText('البيانات لا تُحذف أبدًا');
  await expectNothingClipped(page, 'change business type');
  await change.getByRole('button', { name: 'تطبيق التغيير' }).click();
  await expect(change.getByRole('status')).toHaveText('تغيّر نوع النشاط.');

  await expect(page.getByRole('banner')).toContainText('حلاق رجالي');
  await openNav(page, 'طابور السيارات');
  await openNav(page, 'مواعيد الكراسي');
});
