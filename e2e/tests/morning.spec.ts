import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M12.6 «ملخص الصباح»: the owner's home shows the day's summary (server-written lines). The api
// container runs the deterministic fake provider during e2e, so the model is never called.
test.use({ serviceWorkers: 'block' });

test('the owner sees «ملخص الصباح» on the home screen @api', async ({ page }) => {
  await signupOwner(page, 'مقهى ملخص الصباح', 'cafe');
  const card = page.getByRole('region', { name: 'ملخص الصباح' });
  await expect(card).toBeVisible();
  await expect(card.getByRole('listitem').first()).toHaveText('لم تُسجَّل مبيعات أمس.');
});
