import { expect, test } from '@playwright/test';
import { openNav, signupOwner, showAllLinks, openDesignerTab } from './auth-helpers';

// M7.7e (PRD 9.4): turning the cashier module off hides it everywhere; turning it on restores it.
test.use({ serviceWorkers: 'block' });

async function publish(page: import('@playwright/test').Page, change: string) {
  await page.getByRole('button', { name: 'نشر التغييرات' }).click();
  const dialog = page.getByRole('dialog', { name: 'نشر هذه التغييرات؟' });
  await expect(dialog).toContainText(change);
  await dialog.getByRole('button', { name: 'نشر التغييرات' }).click();
  await expect(page.getByText('نُشرت التغييرات')).toBeVisible();
}

test('cashier module off hides the cashier, on brings it back @api', async ({ page }) => {
  test.slow(); // sign-up + two designer publishes
  await signupOwner(page, 'مقهى الوحدات', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  await openNav(page, 'المصمّم');
  await openDesignerTab(page, 'متقدم');
  const panel = page.getByRole('region', { name: 'الوحدات' });
  await panel.getByRole('checkbox', { name: 'الكاشير' }).uncheck();
  await publish(page, 'إيقاف وحدة «الكاشير»');
  await showAllLinks(page);
  await expect(nav.getByRole('link', { name: 'الكاشير' })).toHaveCount(0);

  await page.goto('/pos');
  await expect(page.getByRole('status').filter({ hasText: 'وحدة الكاشير متوقفة. فعّلها من المصمّم.' })).toBeVisible();
  await page.getByRole('link', { name: 'افتح المصمّم' }).click();
  await openDesignerTab(page, 'متقدم');
  await page.getByRole('region', { name: 'الوحدات' }).getByRole('checkbox', { name: 'الكاشير' }).check();
  await publish(page, 'تفعيل وحدة «الكاشير»');
  await openNav(page, 'الكاشير');
  await expect(page.getByLabel('المبلغ الافتتاحي')).toBeVisible();
});
