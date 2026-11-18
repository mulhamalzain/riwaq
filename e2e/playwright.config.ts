import { defineConfig, devices } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

// Production build served by vite preview (PRD 3.3). The dev server stalled under
// parallel cold module loads (trace showed pages stuck loading source modules).
const BASE_URL = process.env.E2E_BASE_URL ?? 'http://localhost:4173';

export default defineConfig({
  testDir: './tests',
  globalSetup: './global-setup.ts',
  // Artifacts go to the OS temp folder: parallel trace writes inside a user folder
  // (e.g. Downloads, scanned by antivirus) failed with UNKNOWN open errors on Windows.
  outputDir: join(tmpdir(), 'riwaq-e2e-results'),
  fullyParallel: true,
  // Measured on the dev machine (16 threads, Docker + preview server alongside): 141 tests
  // passed 141/141 at 2 workers; at 3-4 workers 2-17 tests timed out at varying steps while
  // the API itself answered in <0.6s. Override with E2E_WORKERS on a bigger CI machine.
  workers: Number(process.env.E2E_WORKERS ?? 2),
  forbidOnly: true,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  expect: {
    // 10s (default 5s): with 147 tests on 6 devices, WebKit page transitions (fresh context:
    // route chunk + 2-3 API calls) occasionally passed 5s under parallel load while the API
    // answered in <0.6s; every such step passes in isolation. Profiling is tracked (M18).
    timeout: 10_000,
    toHaveScreenshot: { maxDiffPixelRatio: 0.001, animations: 'disabled' },
  },
  use: {
    baseURL: BASE_URL,
    locale: 'ar-SA',
    timezoneId: 'Asia/Riyadh',
    trace: 'retain-on-failure',
  },
  // Tags pick which devices run what (no skip() in tests, PRD 18.4):
  // @visual baselines on two desktops + one phone, @keyboard once, @zoom desktop + phone.
  projects: [
    { name: 'chromium-desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } },
    { name: 'webkit-desktop', grepInvert: /@keyboard|@zoom/, use: { ...devices['Desktop Safari'], viewport: { width: 1440, height: 900 } } },
    { name: 'iphone-13', grepInvert: /@keyboard/, use: { ...devices['iPhone 13'] } },
    { name: 'iphone-se', grepInvert: /@visual|@keyboard|@zoom/, use: { ...devices['iPhone SE'] } },
    { name: 'ipad-landscape', grepInvert: /@visual|@keyboard|@zoom/, use: { ...devices['iPad (gen 7) landscape'] } },
    { name: 'pixel-7', grepInvert: /@visual|@keyboard|@zoom/, use: { ...devices['Pixel 7'] } },
  ],
  // Local only (PRD 2.1/18.4): never point this at a live site.
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: 'npx vite build --mode e2e && npx vite preview',
        cwd: '../apps/web',
        url: BASE_URL,
        reuseExistingServer: false,
        timeout: 240_000,
      },
});
