# دليل بناء تطبيق المتجر الخاص (Capacitor — App Store وGoogle Play)

هذا الدليل مخصص لمالك المنصة أو صاحب النشاط عند الرغبة في تغليف المنيو العام (`/s/<slug>`) كتطبيق أصلي عبر **Capacitor** ورفعه إلى المتاجر. **لا ينفّذ النظام أي نشر تلقائي ولا ينشئ حسابات مطوّرين.**

## المتطلبات
- Node.js 22+
- حساب Apple Developer (للنشر على App Store عبر Xcode على macOS)
- حساب Google Play Console (للنشر على Google Play عبر Android Studio)
- رابط المنيو العام الفعّال للمحل (مثل: `https://riwaq.sa/s/<slug>`)

## خطوات التغليف المحلية (اختياري عند الحاجة)
1. أنشئ مجلدًا خارجيًا لتطبيق المتجر (خارج مستودع `riwaq` أو في مسار بناء مخصص):
   ```cmd
   mkdir riwaq-store-app && cd riwaq-store-app
   npm init -y
   npm install @capacitor/core @capacitor/cli
   npx cap init "<اسم المحل>" "sa.riwaq.<slug>"
   ```
2. في `capacitor.config.ts`، وجّه `server.url` إلى رابط المنيو العام للنشاط:
   ```ts
   import type { CapacitorConfig } from '@capacitor/cli';

   const config: CapacitorConfig = {
     appId: 'sa.riwaq.<slug>',
     appName: '<اسم المحل>',
     webDir: 'www',
     server: {
       url: 'https://riwaq.sa/s/<slug>',
       cleartext: false,
     },
   };

   export default config;
   ```
3. أضف المنصات المطلوبة:
   ```cmd
   npx cap add android
   npx cap add ios
   ```
4. استبدل أيقونة التطبيق وشاشة البداية بشعار النشاط المرفوع من لوحة «رِواق»، ثم افتح المشروع في Android Studio أو Xcode للتوقيع والرفع اليدوي:
   ```cmd
   npx cap open android
   npx cap open ios
   ```

> **ملاحظة:** للعملاء على الجوال مباشرةً، يوفّر «رِواق» تطبيق PWA قابلًا للتثبيت فورًا من المتصفح عبر `/api/v1/public/s/<slug>/manifest.webmanifest` دون الحاجة إلى المتاجر.
