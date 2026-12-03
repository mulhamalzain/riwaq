import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';

// M10.5 (PRD 13.8): a restaurant books a table; the same table at an overlapping time is
// refused in Arabic, another table is fine; the calendar shows time, table and name.
test.use({ serviceWorkers: 'block' });

test('table reservations without overlaps @api', async ({ page }) => {
  test.slow(); // sign-up and three forms
  await signupOwner(page, 'مطعم الحجوزات', 'restaurant');
  const [yyyy, mm] = new Date(Date.now() + 3 * 3600_000).toISOString().slice(0, 7).split('-');
  const book = async (name: string, minute: string, table?: string) => {
    await openNav(page, 'حجز الطاولات');
    await page.getByRole('link', { name: 'حجز طاولة جديد' }).click();
    await page.getByLabel('اسم العميل').fill(name);
    if (table) await page.getByLabel('الطاولة').selectOption({ label: table });
    const when = page.getByRole('group', { name: 'الموعد' });
    await when.getByLabel('اليوم').selectOption('21');
    await when.getByLabel('الشهر').selectOption(mm!);
    await when.getByLabel('السنة').fill(yyyy!);
    await when.getByLabel('الساعة').selectOption('7');
    await when.getByLabel('الدقيقة').selectOption(minute);
    await when.getByLabel('ص أو م').selectOption({ label: 'م' });
    await page.getByRole('button', { name: 'حفظ' }).click();
  };

  await book('سالم', '00');
  const shown = (text: string) => page.getByText(text, { exact: true }).filter({ visible: true });
  await expect(shown('7:00 م · طاولة 1 · سالم')).toHaveCount(1);
  await book('فهد', '30');
  await expect(page.getByText('هذا الموعد محجوز عند طاولة 1. اختر وقتًا آخر.')).toBeVisible();
  await book('فهد', '30', 'طاولة 2');
  await expect(shown('7:30 م · طاولة 2 · فهد')).toHaveCount(1);
});
