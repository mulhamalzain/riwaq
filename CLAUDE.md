# CLAUDE.md — قواعد مشروع «رِواق» الدائمة

اقرأ أولًا: `HANDOFF.md` (الحالة الحالية والخطوة التالية) ثم `docs/research/PRD_v1.md` (المواصفات الكاملة).
تنبيه: إن لم يكن `docs/research/PRD_v1.md` موجودًا فاطلبه من المالك قبل أي عمل على ميزات جديدة.

## القاعدة العربية الصارمة
- كل ما يظهر لأي مستخدم بالعربية الفصحى البسيطة فقط: النصوص، `aria-label`، `placeholder`، `alt`، `title`، رسائل الخادم، الإيصالات، ملف manifest.
- نصوص الواجهة في `apps/web/src/i18n/ar.json` فقط، ورسائل الخادم في `services/api/app/core/messages.py` فقط. ممنوع نص حرفي في JSX (قاعدة ESLint تمنعه).
- أرقام غربية، المبالغ أعداد صحيحة بالهللة، رمز العملة بعد المبلغ، التوقيت `Asia/Riyadh` والتخزين UTC.
- بلا رموز تعبيرية ولا عبارات مبالغة. صيغ الجمع العربية عبر i18next (`_zero/_one/_two/_few/_many/_other`).
- التدقيق: `python scripts/tasks.py audit` يجب أن يعطي صفرًا.

## Git
- الفرع `dev` فقط لكل تعديل. ممنوع إنشاء فروع أو worktree بفروع جديدة.
- ممنوع الدفع إلى `main`، ممنوع `--force` و`--force-with-lease`، ممنوع إعادة كتابة التاريخ أو `--no-verify`.
- قبل كل التزام: `git status` و`git diff --staged`. ممنوع رفع `.env`، `.agent/`، `node_modules`، `dist`، قواعد بيانات، مفاتيح.
- بعد الدفع: تحقق أن `git rev-parse HEAD` = `git rev-parse origin/dev`.
- بوابة قبل الدفع: الخطاف `.githooks/pre-push` يشغّل `python scripts/tasks.py verify` (lint + audit + اختبارات API والواجهة) ويمنع الدفع عند أي فشل. فعّله مرة لكل نسخة: `python scripts/tasks.py hooks`. ممنوع تجاوزه بـ `--no-verify`.
- نهاية رسالة الالتزام: `Co-Authored-By` حسب تعليمات الجلسة.

## الحلقة الحتمية (ملخص القسم 3 من PRD v1)
- البند لا يُعلن «منجز بدليل» إلا بعد: اختبار كُتب أولًا وفشل، ثم نجح، ثم نجحت حزمة المرحلة + lint + types + audit.
- عند الفشل: فرضية واحدة في كل مرة مع دليل. ممنوع `skip` أو `.only` أو إضعاف التحقق أو رفع المهلات بلا سبب مقاس ومكتوب.
- لا رقم ولا حالة بلا تشغيل حقيقي. ما لم يُختبر يُكتب «لم يُختبر — السبب».
- السجل المحلي في `.agent/` (غير مرفوع): `checklist.md`، `decisions.md`، `evidence.md`، `state.json`.

## أوامر التشغيل على هذا الجهاز (ويندوز، `make` غير مثبت)
```
python scripts/tasks.py setup | audit | lint | test-api | test-web | build | test-e2e
docker compose --env-file .env -f infra/docker-compose.yml up -d --build
```
- pnpm عبر `npx --yes pnpm@9.15.9` (corepack معطوب هنا). Python 3.12 عبر `uv`.
- اختبارات API تحتاج Docker (testcontainers). اختبارات e2e تحتاج حزمة Compose تعمل، وتعمل على بناء الإنتاج (`vite preview` على 4173) بعاملين فقط.
- Postgres الخاص بالمشروع على 55432 (5432 مشغول بنسخة مثبتة على الجهاز — لا تلمسها).
- الملفات المولّدة لا تُعدّل يدويًا: `packages/ui/src/tokens.css` (`scripts/gen_tokens.py`)، `packages/config-schema/src/types.ts` و`services/api/app/config_engine/models.py` (`scripts/gen_config_types.py`).

## الهوية
- الاسم في الثابت `BRAND` فقط (`packages/brand/brand.ts` و`services/api/app/core/brand.py`).
- الألوان والمقاسات من الرموز فقط (`packages/brand/tokens.json` → `tokens.css`)؛ `scripts/check_tokens_usage.py` يرفض القيم الخام.
- ممنوعات الشكل المصطنع: القسم 6.5 من PRD v1 (لا تدرجات بنفسجية، لا زجاج، لا رموز تعبيرية، لا ✨، إجراء رئيسي واحد لكل شاشة).

## الأمان
- لا أسرار في الكود أو الالتزامات؛ كل الأسرار في `.env` (المرفوع `.env.example` فقط). `gitleaks` ضمن `audit`.
- كل مسار API يعلن مستوى وصول (`public` / `authenticated` / `member` / `require(...)`)؛ `scripts/check_permissions.py` يفشل غير ذلك.
- كل جدول مستأجر فيه `tenant_id` وRLS مفروضة؛ `scripts/check_rls.py` يتحقق. الدور `riwaq_app` لا يملك الجداول ولا يتجاوز RLS.
- الفواتير وسجل التدقيق وتاريخ الإعدادات وXML الموقّع للإضافة فقط — لا تمنح UPDATE/DELETE عليها.
- لا اختبار ولا تحميل ولا سكربت ضد أي موقع حي أو موقع منافس. لا ذكر لأسماء المنافسين في الكود (`scripts/brand_sweep.py`).
- لا نشر على خوادم حية، ولا إنشاء حسابات خارجية نيابة عن المالك، ولا ادعاء «متوافق مع الهيئة» قبل اجتياز المحاكاة الرسمية.

## قاعدة تحديث التسليم
قبل نهاية أي جلسة أو عند تجاوز السياق 70%: حدّث `HANDOFF.md` (الحالة، الأرقام مع الـ SHA، المحاولات الفاشلة، الخطوة التالية، ونسخة `.agent/`) ثم التزم وادفع إلى `dev`.
