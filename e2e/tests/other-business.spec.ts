import { expect, test } from '@playwright/test';
import { chooseBusinessType, loginWithOtp, openNav, randomPhone } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 7 (M9.6): «نشاط آخر» — honey sold with delivery and a monthly subscription ->
// proposed system -> change the choices -> start. Built from existing parts by fixed rules.
test.use({ serviceWorkers: 'block' });

test('path 7: describe, choose, review, change, start @api', async ({ page }) => {
  test.slow(); // sign-up, two reviews, the new shop
  await loginWithOtp(page, randomPhone());
  await page.getByLabel('اسم النشاط').fill('عسل الجبل');
  await chooseBusinessType(page, 'other');
  await page.getByLabel('صف نشاطك بجملة أو جملتين').fill('نبيع العسل ونوصّله للبيوت، وعندنا اشتراك شهري');
  const needs = page.getByRole('group', { name: 'اختر ما تحتاجه' });
  await expect(needs.getByLabel('بيع سريع (كاشير)')).toBeChecked();
  await needs.getByLabel('توصيل').check();
  await needs.getByLabel('اشتراكات شهرية').check();
  await expect(needs.getByText('ولاء العملاء')).toHaveCount(0); // not built yet: never offered
  await page.getByRole('button', { name: 'ابدأ' }).click();

  await expect(page.getByRole('heading', { name: 'جهّزنا لك نظامًا مقترحًا. راجعه قبل البدء.' })).toBeVisible();
  const plan = page.getByRole('region', { name: 'النظام المقترح' });
  await expect(plan).toContainText('طلبات التوصيل');
  await expect(plan).toContainText('الاشتراكات');
  await expect(plan).not.toContainText('آجل');
  await expectNothingClipped(page, 'proposed system');

  await page.getByRole('button', { name: 'تعديل الاختيارات' }).click();
  await page.getByRole('group', { name: 'اختر ما تحتاجه' }).getByLabel('بيع بالآجل').check();
  await page.getByRole('button', { name: 'ابدأ' }).click();
  await expect(plan).toContainText('آجل');
  await page.getByRole('button', { name: 'ابدأ بهذا النظام' }).click();

  await expect(page.getByRole('heading', { name: 'أهلًا بك في عسل الجبل' })).toBeVisible();
  await openNav(page, 'طلبات التوصيل');
  await openNav(page, 'الاشتراكات');
});
