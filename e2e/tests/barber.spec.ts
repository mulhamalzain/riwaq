import { expect, test } from '@playwright/test';
import { openNav, signupOwner } from './auth-helpers';
import { expectNothingClipped } from './clip';

// PRD 18.2 path 3 (M9.4), the part that does not need the public menu (M13): a booking shows on
// the calendar with its time and chair, and booking the same chair at an overlapping time is
// refused in Arabic. Another chair at the same time is fine.
test.use({ serviceWorkers: 'block' });

test('path 3: bookings per chair, overlap refused in Arabic @api', async ({ page }) => {
  test.slow(); // sign-up and three forms
  await signupOwner(page, 'حلاق المسار', 'barber');
  const [yyyy, mm] = new Date(Date.now() + 3 * 3600_000).toISOString().slice(0, 7).split('-'); // Riyadh month
  const book = async (name: string, minute: string, chair?: string) => {
    await openNav(page, 'مواعيد الكراسي');
    await page.getByRole('link', { name: 'حجز جديد' }).click();
    await page.getByLabel('اسم العميل').fill(name);
    if (chair) await page.getByLabel('الكرسي').selectOption({ label: chair });
    const when = page.getByRole('group', { name: 'الموعد' });
    await when.getByLabel('اليوم').selectOption('20');
    await when.getByLabel('الشهر').selectOption(mm!);
    await when.getByLabel('السنة').fill(yyyy!);
    await when.getByLabel('الساعة').selectOption('10');
    await when.getByLabel('الدقيقة').selectOption(minute);
    await expect(page.getByLabel('المدة بالدقائق')).toHaveValue('30');
    await page.getByRole('button', { name: 'حفظ' }).click();
  };

  await book('سالم', '00');
  // Desktop: inside the day cell. Phones: in the month list under the grid.
  const shown = (text: string) => page.getByText(text, { exact: true }).filter({ visible: true });
  await expect(shown('10:00 ص · الكرسي 1 · سالم')).toHaveCount(1);

  await book('فهد', '15');
  await expect(page.getByText('هذا الموعد محجوز عند الكرسي 1. اختر وقتًا آخر.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'حفظ' })).toBeVisible(); // still on the form

  await book('فهد', '15', 'الكرسي 2');
  await expect(shown('10:15 ص · الكرسي 2 · فهد')).toHaveCount(1);
  await expectNothingClipped(page, 'barber calendar');
});
