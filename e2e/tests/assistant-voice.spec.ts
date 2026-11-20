import { expect, test } from '@playwright/test';
import { signupOwner } from './auth-helpers';

// M8.10 (PRD 10.5): the microphone shows only where Arabic recognition really works.
test.use({ serviceWorkers: 'block' });

async function openAssistant(page: import('@playwright/test').Page) {
  await page.getByRole('button', { name: 'اسأل رِواق' }).click();
  const panel = page.getByRole('dialog', { name: 'مساعد رِواق' });
  await expect(panel).toBeVisible();
  return panel;
}

test('no speech recognition in the browser: no microphone button', async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    delete w.SpeechRecognition;
    delete w.webkitSpeechRecognition;
  });
  await signupOwner(page, 'مقهى بلا صوت', 'cafe');
  const panel = await openAssistant(page);
  await expect(panel.getByLabel('اكتب طلبك')).toBeVisible();
  await expect(panel.getByRole('button', { name: 'تحدث بطلبك' })).toHaveCount(0);
});

test('Arabic recognition refused at runtime: the microphone hides and the owner is told to type', async ({ page }) => {
  await page.addInitScript(() => {
    class RefusingRecognition {
      lang = '';
      interimResults = true;
      onresult = null;
      onerror: ((e: { error: string }) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        setTimeout(() => {
          this.onerror?.({ error: 'language-not-supported' });
          this.onend?.();
        }, 50);
      }
      stop() {}
    }
    const w = window as unknown as Record<string, unknown>;
    w.SpeechRecognition = RefusingRecognition;
    w.webkitSpeechRecognition = RefusingRecognition;
  });
  await signupOwner(page, 'مقهى الصوت', 'cafe');
  const panel = await openAssistant(page);
  await panel.getByRole('button', { name: 'تحدث بطلبك' }).click();
  await expect(panel.getByRole('status').filter({ hasText: 'الإدخال الصوتي غير متاح في هذا المتصفح. اكتب طلبك.' })).toBeVisible();
  await expect(panel.getByRole('button', { name: /تحدث بطلبك|إيقاف الاستماع/ })).toHaveCount(0);
  await expect(panel.getByLabel('اكتب طلبك')).toBeEnabled();
});
