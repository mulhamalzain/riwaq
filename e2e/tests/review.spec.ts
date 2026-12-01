import { expect, test } from '@playwright/test';
import { openDesignerTab, openNav, signupOwner } from './auth-helpers';

// UX-1.12: findings of the heuristic review (2026-12-01). Each line failed before its fix.
test.use({ serviceWorkers: 'block' });

test('an unknown address says so and offers a way out @api', async ({ page }) => {
  await page.goto('/nothing-here');
  await expect(page.getByRole('heading', { level: 1, name: 'الصفحة غير موجودة' })).toBeVisible();
  await page.getByRole('link', { name: 'العودة إلى البداية' }).click();
  await expect(page).toHaveURL(/\/$/);
  await signupOwner(page, 'مطعم الطريق', 'restaurant');
  await page.goto('/nothing-here');
  await page.getByRole('link', { name: 'العودة إلى البداية' }).click();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في مطعم الطريق' })).toBeVisible();
  await page.goto('/app/nothing');
  await expect(page.getByRole('heading', { level: 1, name: 'هذه الشاشة غير موجودة.' })).toBeVisible();
  await page.getByRole('button', { name: 'العودة إلى الرئيسية' }).click();
  await expect(page.getByRole('heading', { name: 'أهلًا بك في مطعم الطريق' })).toBeVisible();
});

test('empty screens name what is missing and lead on; home has one main action @api', async ({ page }) => {
  await signupOwner(page, 'خياط الفراغ', 'tailor_men');
  const main = page.getByRole('main');
  const primary = async () => main.locator('button, a').evaluateAll((els) => {
    const want = getComputedStyle(document.documentElement).getPropertyValue('--primary').trim();
    const probe = document.createElement('i');
    probe.style.color = want;
    document.body.append(probe);
    const rgb = getComputedStyle(probe).color;
    probe.remove();
    return els.filter((e) => getComputedStyle(e).backgroundColor === rgb).map((e) => e.textContent);
  });
  await expect(page.getByRole('button', { name: 'افتح الكاشير' })).toBeVisible();
  expect(await primary()).toEqual(['افتح الكاشير']);
  await expect(page.getByText('أضف الرقم الضريبي لتفعيل الفوترة الإلكترونية')).toHaveCount(1);

  await openNav(page, 'العملاء');
  await expect(page.getByText('لا يوجد عملاء بعد.')).toBeVisible();
  await openNav(page, 'الفواتير');
  await page.getByRole('button', { name: 'افتح الكاشير' }).click();
  await expect(page.getByRole('heading', { name: 'فتح الصندوق' })).toBeVisible();

  // A shop of services has no stock: the designer does not offer a stock metric.
  await openDesignerTab(page, 'الرئيسية');
  await expect(page.getByText('مبيعات اليوم')).toBeVisible();
  await expect(page.getByText('منتجات قاربت على النفاد')).toHaveCount(0);
});

test('dates are Arabic, never the browser language @api', async ({ page }) => {
  await signupOwner(page, 'مغسلة التاريخ', 'car_wash');
  await page.goto('/app/customers/new');
  const date = page.getByRole('group', { name: 'تاريخ الميلاد' });
  await expect(date).toBeVisible();
  await expect(page.locator('input[type=date], input[type=time], input[type=datetime-local]')).toHaveCount(0);
  await page.getByLabel('اسم العميل').fill('سارة');
  await date.getByLabel('اليوم').selectOption('9');
  await date.getByLabel('الشهر').selectOption('مايو');
  await date.getByLabel('السنة').fill('1995');
  await page.getByRole('button', { name: 'حفظ' }).click();
  await page.getByRole('link', { name: 'سارة' }).click();
  await expect(date.getByLabel('السنة')).toHaveValue('1995');
  await expect(date.getByLabel('الشهر')).toHaveValue('05');
});
