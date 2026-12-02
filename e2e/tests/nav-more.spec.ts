import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// Phones: «المزيد» opens the rest of the menu above the bottom bar. Once the owner goes to another
// screen it must stay closed, also when they come back to the screen where they opened it:
// an open menu covers the form's «حفظ» button (found by the barber path, M9.4).
// Larger screens have no «المزيد»; there every link is on screen.
test.use({ serviceWorkers: 'block' });

test('«المزيد» does not reopen on a screen visited again @api', async ({ page }) => {
  await signupOwner(page, 'حلاق القائمة', 'barber');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });
  const more = nav.getByRole('button', { name: 'المزيد' });
  const calendar = nav.getByRole('link', { name: 'مواعيد الكراسي', exact: true });
  await expect(nav.getByRole('link', { name: 'الخدمات', exact: true })).toBeVisible(); // menu loaded
  if (!(await more.isVisible())) {
    await expect(calendar).toBeVisible();
    return;
  }
  await more.click();
  await expect(more).toHaveAttribute('aria-expanded', 'true');
  await calendar.click();
  await expect(more).toHaveAttribute('aria-expanded', 'false');
  await nav.getByRole('link', { name: 'الرئيسية', exact: true }).click();
  await expect(page).toHaveURL(/\/home$/);
  await expect(more).toHaveAttribute('aria-expanded', 'false'); // was reopening here
  // A link to the screen already open closes the menu too.
  await page.goto('/app/chair_calendar');
  await more.click();
  await calendar.click();
  await expect(more).toHaveAttribute('aria-expanded', 'false');
});
