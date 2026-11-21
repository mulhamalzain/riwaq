import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M7.7g (PRD 9.4): logo screen, logo on the receipt, and the assistant's «خذني إلى هناك»
// opening the logo screen directly. Uploads go to the real S3 store of the Compose stack.
test.use({ serviceWorkers: 'block' });

// 64x64 PNG (teal) made with Pillow; the server re-encodes whatever it receives.
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAgUlEQVR4nNXOMREAIBDAsFIDWGPGvxBE/MA1CrL2PZRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMRJnMT5OzD1AB+OATm0RQhuAAAAAElFTkSuQmCC',
  'base64',
);

test('logo upload shows on the receipt; the assistant opens the logo screen @api', async ({ page }) => {
  test.slow(); // sign-up + upload + shift + sale + assistant
  await signupOwner(page, 'مقهى الشعار', 'cafe');
  const nav = page.getByRole('navigation', { name: 'القائمة الرئيسية' });

  await page.getByRole('button', { name: 'اسأل رِواق' }).click();
  const assistant = page.getByRole('dialog', { name: 'مساعد رِواق' });
  await assistant.getByLabel('اكتب طلبك').fill('كيف أغير الشعار؟');
  await assistant.getByRole('button', { name: 'إرسال' }).click();
  await assistant.getByRole('link', { name: 'خذني إلى هناك' }).click();
  await expect(page).toHaveURL(/\/designer\?panel=logo$/);
  await expect(page.getByRole('heading', { level: 2, name: 'الشعار' })).toBeFocused();

  const panel = page.getByRole('region', { name: 'الشعار' });
  await expect(panel.getByText('لا يوجد شعار بعد.')).toBeVisible();
  await panel.getByLabel('اختر صورة الشعار').setInputFiles({ name: 'logo.png', mimeType: 'image/png', buffer: PNG });
  await expect(panel.getByRole('status')).toHaveText('حُفظ الشعار.');
  await expect(panel.getByRole('img', { name: 'شعار المحل' })).toBeVisible();

  await page.getByRole('button', { name: 'إغلاق المساعد' }).click(); // the panel stays open while you work
  await nav.getByRole('link', { name: 'الكاشير' }).click();
  await page.getByLabel('المبلغ الافتتاحي').fill('100');
  await page.getByRole('button', { name: 'فتح الصندوق' }).click();
  await page.getByRole('button', { name: /^لاتيه/ }).click();
  await page.getByRole('button', { name: 'دفع', exact: true }).click();
  await page.getByRole('button', { name: 'تأكيد الدفع' }).click();
  await expect(page.locator('article.receipt').getByRole('img', { name: 'شعار المحل' })).toBeVisible();
});
