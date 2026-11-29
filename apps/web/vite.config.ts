import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Installable app + offline shell for the cashier (PRD 13.14, 15.1). API calls are never
    // cached by the service worker; offline sales go through the IndexedDB outbox instead.
    VitePWA({
      registerType: 'autoUpdate',
      injectRegister: 'auto',
      includeAssets: ['icon.svg'],
      manifest: {
        name: 'رِواق',
        short_name: 'رِواق',
        description: 'الكاشير والمخزون والعملاء والفواتير لمحلك.',
        lang: 'ar',
        dir: 'rtl',
        start_url: '/pos',
        scope: '/',
        display: 'standalone',
        background_color: '#FAF8F4',
        theme_color: '#0F5A50',
        icons: [{ src: '/icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }],
      },
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [/^\/api\//],
        maximumFileSizeToCacheInBytes: 3_000_000,
      },
    }),
  ],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8000' } },
  preview: { port: 4173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8000' } },
  // Two workers: the icon library opens thousands of files, and with one worker per core this
  // 7.4 GB Windows machine sometimes fails to open them («Cannot find module», 4 times by 2026-11-29).
  test: { environment: 'jsdom', setupFiles: ['./src/test-setup.ts'], css: false, maxWorkers: 2 },
});
