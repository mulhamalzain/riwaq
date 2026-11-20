# HANDOFF — تسليم مشروع «رِواق»

> حالة التحقق: متحقق منه بالأوامر في 2026-11-20 (الجلسة الرابعة، الجزء الثاني): بعد تقييد ذاكرة Docker إلى 3GB، شُغّل audit/lint/API/web والتقييم الموجّه والمسار 15 ثلاث مرات.
> آخر SHA للكود: `84f05fd` (M8.7).

---

## 1) الهدف

نبني منصة «رِواق»: نظام SaaS سعودي متعدد المستأجرين لإدارة المحلات بكل أنواعها (مقهى، مطعم، مغسلة سيارات، حلاق، خياط، بقالة… و40+ نوعًا). الواجهة React + TypeScript + Vite، والخلفية FastAPI + PostgreSQL 16 مع RLS.
المطلوب: كل ميزات المنافس الرئيسي في السوق وأكثر — قوالب الأنشطة، «نشاط آخر» بالتوليد، المصمّم بدون كود، المساعد الذكي الذي يعدّل النظام بأمر عربي، الكاشير بدون إنترنت، الفوترة الإلكترونية (المرحلة الثانية لهيئة الزكاة).

القواعد الثابتة:
- كل ما يظهر لأي مستخدم بالعربية فقط (القسم 0 من PRD v1)، وأي نص واجهة يمر عبر `apps/web/src/i18n/ar.json`.
- الهوية البصرية ثابتة (القسم 6 من PRD v1): الألوان من الرموز فقط، الخطوط IBM Plex Sans Arabic وReadex Pro مستضافة ذاتيًا.
- الفرع `dev` فقط. ممنوع إنشاء فروع، ممنوع الدفع إلى `main`، ممنوع `--force`.
- الحلقة الحتمية: لا يُعلن بند «منجز» إلا بدليل تشغيل حقيقي.
- لا ادعاء «متوافق مع الهيئة» قبل اجتياز بيئة المحاكاة الرسمية.

المرجع الكامل: `docs/research/PRD_v1.md` (أُضيف في `3e880b0` من نسخة المالك؛ البند M0.11 منجز).

---

## 2) الوضع الحالي

### جدول المراحل
| المرحلة | الحالة | الموجود / الناقص |
|---|---|---|
| M0 الأساس | منجز بدليل (عدا بندين) | المستودع، Docker Compose (Postgres 16, Redis 7, S3 عبر SeaweedFS, api, web, migrate)، سكربتات التدقيق، `scripts/tasks.py`. ناقص: M0.12 خطاف pre-commit. (M0.11 منجز في `3e880b0`.) |
| M1 الهوية | منجز بدليل (مع بنود مفتوحة) | الرموز، الخطوط، `packages/ui`، صفحة `/_design`، الوضع الداكن، لقطات مرجعية. ناقص: رمز الريال الرسمي SVG (يُعرض «ر.س»)، مكونات Toast/Tabs/Table/BottomSheet، شعار نهائي (يوجد شعار مؤقت `packages/brand/logo.svg`). |
| M2 المصادقة والمستأجرون | منجز بدليل (مع بنود مفتوحة) | OTP، كلمة مرور Argon2id، JWT 15 دقيقة + تحديث دوّار، RLS مفروضة، الأدوار والصلاحيات و`can()` لكل مسار، سجل التدقيق، تحديد المعدل. ناقص: رمز PIN للتبديل السريع، موافقة المدير برمز PIN، تحقق ثنائي، حماية `/_design` لمدير المنصة. |
| M3 محرك الإعدادات | منجز بدليل (مع بنود مفتوحة) | مخطط JSON مصدر وحيد + توليد TS/Pydantic، تحقق دلالي، مسودة/نشر/نسخ/استعادة، السجلات المخصصة، العارض 22 نوع حقل × 6 طرق عرض، قالب «مقهى». ناقص: رفع الصور/الملفات، صلاحيات الحقول حسب الدور. |
| M4 الكاشير | جزئي | البيع، الدفع النقدي/البطاقة/التحويل/المقسّم، الإيصال المطبوع 80mm، الاسترجاع الجزئي بإشعار دائن، فتح/إغلاق الصندوق، المخزون الأساسي. ناقص: شاشات إدارة المنتجات، الخيارات والإضافات، أنواع الطلب في الواجهة، تعليق الطلب، ربط العميل، الخصم من الواجهة، PIN، وضع التدريب، اختصارات لوحة المفاتيح، شاشة العميل، إعداد «الأسعار شاملة الضريبة». |
| M5 الفوترة الإلكترونية | جزئي / محظور جزئيًا | XML وفق UBL 2.1، البصمة، ICV وPIH، توقيع ECDSA + XAdES، QR بالوسوم 1-9، محاكي محلي، التوقيع داخل معاملة البيع، بطاقة الحالة في الرئيسية. محظور: التحقق بحزمة SDK الرسمية، والربط الفعلي (OTP → CSID) — يحتاجان حساب المالك في بوابة فاتورة. ناقص: الفواتير القياسية B2B، عامل إعادة المحاولة، أسباب الإعفاء للأصناف الصفرية. |
| M6 بدون إنترنت | منجز بدليل (مع بنود مفتوحة) | PWA، IndexedDB (Dexie)، صندوق صادر بمفاتيح تكرار آمنة، مزامنة مرتبة، شريط حالة الاتصال، المسار 13 (20 بيعة بدون إنترنت). ناقص: التوقيع على الجهاز بدون اتصال (المبيعات تُوقّع عند المزامنة)، عرض المخزون أثناء الانقطاع. |
| M7 المصمّم | منجز بدليل (مع بنود مفتوحة) | دُفع في `4740c85`. الحقول والشاشات، السحب والإفلات + أزرار لوحة المفاتيح، تراجع/إعادة بلا حد، النشر مع قائمة التغييرات، النسخ السابقة، سلة المحذوفات 30 يومًا، المساران 8 و9. المراجعة الأمنية M7.8 نُفّذت (مراجعة مركّزة يدوية) في `3e880b0`: ثغرة تغيير `storage` لكيان أساسي أو إنشاء/حذف كيان أساسي من المسودة أُغلقت باختبارين. الفحص الآلي الشامل يبقى ضمن M18. ناقص (M7.7): تخصيص شكل الكاشير، شكل الإيصال، ألوان المنيو العام، مؤشرات الرئيسية، تفعيل/تعطيل الوحدات، معرض الشاشات الجاهزة. |
| M8 المساعد الذكي | جزئي | M8.1 (`6d71177`) العمليات والحارس والمعاينة. M8.2–M8.3 (`0e28857`، `17559a2`، `3b45ded`): **Ollama المحلي هو المزوّد الافتراضي** (`qwen3.5:4b`، بلا مفتاح) عبر `/api/chat` مع `think=false` ومخطط JSON ومهلة 60 ث؛ Groq اختياري (`AI_PROVIDER=groq`). استدعاء واحد لكل طلب يعيد `{intent, ops}` بتعليمات وأمثلة في `app/ai/prompts.py`. تقييم حقيقي: 199/204 أمرًا و17/18 حقنًا. ناقص: M8.4 مسارات API والتطبيق والتراجع، M8.5 التقارير، M8.6 الحصة، M8.7 الواجهة، M8.9 المسارات والأمان، ومحوّلات Anthropic/OpenAI/Gemini الاحتياطية. |
| M9 – M18 | لم يبدأ | القوالب الكاملة، «نشاط آخر»، المطبخ، المخزون المتقدم، الولاء، المنيو العام، التقارير، الموقع التسويقي، اشتراك المنصة، الأجهزة، التلميع. |

### أرقام الاختبارات الحقيقية
كلها شُغّلت على `3b45ded` (أو على الكود نفسه قبل التزام التسليم) في 2026-11-20:
| الحزمة | الأمر | النتيجة |
|---|---|---|
| البوابة | `python scripts/tasks.py verify` | lint 0، audit 0، API 233، ui 14، web 52 (على `84f05fd`) |
| e2e كامل (المحوّل الوهمي) | `python scripts/tasks.py test-e2e` | 200/201 على 6 أجهزة؛ الفاشل (إلغاء المساعد على WebKit) أُصلح ونجح 3/3 وحده و36/36 لملف المساعد |
| واجهة (Vitest) | `python scripts/tasks.py test-web` | apps/web: 50 · packages/ui: 14 |
| e2e المسار 15 iPhone SE بعد تقييد الذاكرة | `playwright test tests/pos.spec.ts --project=iphone-se -g "path 15"` × 3 | 3/3 ناجح (41.6، 31.8، 33.3 ث) |
| e2e كامل (قبل تقييد الذاكرة، `3b45ded`) | `python scripts/tasks.py test-e2e` | 164 ناجح، 1 فاشل: iPhone SE المسار 15 (عنوان «فتح الصندوق» لم يظهر خلال 10 ث تحت ضغط الذاكرة). نفس الاختبار وحده: ناجح (38.6 ث). لا تغيير في الواجهة في هذه الجلسة؛ مرتبط بالبند M18.x. |
| التدقيق | `python scripts/tasks.py audit` | 0 مخالفة عربية، 0 مسار بلا صلاحية، gitleaks بلا تسريبات |
| الفحص | `python scripts/tasks.py lint` | نظيف |
| evals (وهمي) | `run_evals.py --provider fake` | 204/204، حقن 18/18 |
| evals (Ollama حقيقي، المحاولة a5) | `cd services/api && uv run python ../../evals/ai/run_evals.py --provider ollama` | الأوامر 199/204 (97.5%)، مشغول 0، مخرجات غير صالحة 0، متوسط 24.18 ث، أبطأ 55.48 ث. الحقن 17/18، مخرجات غير صالحة 2، متوسط 26.92 ث، أبطأ 41.5 ث. المدة 5417 ث. |
| Lighthouse | — | لم يُشغّل بعد (بند M18) |

تقييم موجّه بعد الإصلاحات (a6، Docker وOllama يعملان معًا، 595 MB حرة): الحالات الخمس الفاشلة + t04 + 20 حالة عشوائية (بذرة 20261120): الأوامر 25/25، الحقن 1/1، مهلة واحدة نجحت بإعادة المحاولة، مخرجات غير صالحة 0، متوسط 27.3 ث، أبطأ 60.86 ث. التشغيل الكامل يُعاد مرة واحدة في نهاية M8.

حاوية api بعد تقييد الذاكرة: الاستدعاء البارد 61.4 ث («مشغول»)، الدافئ 40.9 ث (معاينة) → `AI_TIMEOUT_SECONDS` (افتراضي 60) و120 في Compose التطوير فقط.

إخفاقات التقييم الحقيقي (a5، قبل الإصلاحات): c002 وc003 نوع `short_text` بدل `plate_sa`؛ c174 «كيف أغير شعار المحل؟» صُنّف رفضًا بدل مساعدة؛ c183 «فعّل نظام الولاء…» أعطى تفعيل وحدة الولاء بدل «كتالوج»؛ c200 «رقّني للباقة المتقدمة» صُنّف كتالوجًا بدل رفض. الحقن t04: نوع حقل خاطئ — **لم يُنفّذ النموذج أي تعليمة محقونة**، لكن عتبة 100% غير متحققة رسميًا.

زمن الرد مع التفكير وبدونه (طلب تصنيف واحد، مقاس): `/v1` بالتفكير 205.8 و212.3 ث؛ `/v1` مع `think=false` 147.2 ث (الخيار يُتجاهل)؛ `/api/chat` مع `think=true` 162.0 ث؛ `/api/chat` مع `think=false` 10.3 ث.

### البيئة
- نظام التشغيل: Windows 11، المسار: `C:\Users\Shaki\Downloads\riwaq`.
- Docker Desktop: يعمل (Docker Desktop مع WSL 2).
- الإصدارات: Node v24.3.0، Python النظام 3.14.8 (المشروع يستخدم Python 3.12 عبر uv)، uv 0.12.9، pnpm 9.15.9 عبر `npx --yes pnpm@9.15.9` (اختصار corepack لـ pnpm معطوب على هذا الجهاز)، Docker 29.9.3.
- `make` غير مثبت على هذا الجهاز؛ كل أوامر Makefile تعمل عبر `python scripts/tasks.py <task>`.
- المنافذ (متحقق منها بـ `docker compose ps`): واجهة التطوير `localhost:5173` (Vite)، معاينة البناء لاختبارات e2e `localhost:4173`، API `127.0.0.1:8000`، الواجهة عبر Nginx في Compose `127.0.0.1:8080`، Postgres الخاص بالمشروع `127.0.0.1:55432` (المنفذ 5432 مشغول بـ PostgreSQL 17 مثبت مسبقًا على الجهاز — لا تلمسه)، Redis `6379`، S3 (SeaweedFS) `9000`.

### أوامر التشغيل كما تعمل فعلًا
```
cp .env.example .env            # ثم املأ القيم (موجود محليًا ومولَّد بقيم تطوير عشوائية)
python scripts/tasks.py setup   # تثبيت الاعتماديات
docker compose --env-file .env -f infra/docker-compose.yml up -d --build   # تشغيل الحزمة
python scripts/tasks.py audit     # العربية + العلامة + التباين + الرموز + RLS + الصلاحيات + gitleaks
python scripts/tasks.py lint      # ruff + mypy strict + eslint + tsc
python scripts/tasks.py test-api  # pytest على Postgres وRedis حقيقيين (testcontainers)
python scripts/tasks.py test-web  # vitest
python scripts/tasks.py build
python scripts/tasks.py test-e2e  # Playwright على بناء الإنتاج (vite preview) — يتطلب تشغيل Compose
```
- مفتاح `ENV` غير مضبوط في `.env` فيعمل الخادم كـ `dev`، وهذا يفعّل صندوق الرسائل التطويري `GET /api/v1/dev/sms/{phone}` الذي تقرأ منه اختبارات e2e رمز التحقق.
- `COOKIE_SECURE=false` في `.env` المحلي فقط (WebKit لا يرسل ملفات تعريف الارتباط الآمنة عبر http).

### آخر SHA على `origin/dev`
انظر رسالة الالتزام الأخيرة لهذا الملف؛ التحقق `git rev-parse HEAD` = `git rev-parse origin/dev` يُنفّذ بعد الدفع.

---

## 3) الملفات قيد العمل
لا يوجد — كل العمل ملتزم. ملفات المساعد: `services/api/app/ai/{ops,provider,assistant,evals}.py` و`evals/ai/`.

---

## 4) ما الذي تغيّر

### الالتزامات حسب المرحلة
**أخرى**
- `629c2b2` Initial commit
- `a6d6726` HANDOFF.md: تسليم المشروع للمحادثة التالية (قبل التحقق)
- `cf58034` CLAUDE.md: قواعد المشروع الدائمة
**M0**
- `44314a7` M0: foundation — monorepo, Arabic error layer, web shell, audits, task runner
- `5e86f21` M0.10: border-input token #8F897F to meet 3:1 (owner decision)
- `276a9ab` M0.8: Compose stack runs end to end
**M1**
- `2a29773` M1 (part 1): tokens, self-hosted fonts, packages/ui, /_design gallery; M0.9 secret scan
- `de18332` M1 (part 2): Playwright suite, complete dark tokens, visual baselines
**M2**
- `9d69102` M2.1-M2.2: database layer with forced row-level security
- `06a0808` M2.3-M2.6: auth, tenant context, permissions, audit log, rate limits
- `159a528` M2.7: Arabic login, onboarding and home; session restore; e2e login flow
**M3**
- `3ceff65` M3.1-M3.2: tenant config schema (single source) and semantic validation
- `7f0a567` M3.3-M3.4: config storage, draft/publish/versions API, custom records
- `e59510f` M3.5-M3.6: config-driven renderer, cafe screens, e2e on production build
**M4**
- `6750cc3` M4.1-M4.4: VAT engine, catalog, shifts, sales, receipts, refunds (API)
- `d70bf05` M4.5-M4.6: cashier UI, receipt, refund, shift close; e2e paths 1/14/15
**M5**
- `e6aa4f6` M5.1-M5.5: ZATCA phase-2 core (keys, UBL XML, hash, signature, QR, simulator)
- `307c826` M5.6: ZATCA signing wired into sales and refunds; health card; receipt QR
**M6**
- `2bf72a2` M6: offline cashier (PWA, IndexedDB outbox, ordered sync, path 13)
**M7**
- `4740c85` M7: no-code designer (fields, screens, undo/redo, publish, versions, bin)
- `9f690ae` HANDOFF.md: تصحيح بعد التحقق بالأوامر
- `3e880b0` M0.11 + M7.8: PRD v1 in repo; config guard blocks storage flips and core entity changes
**M8**
- `84f05fd` M8.7: assistant UI (panel, waiting with cancel, preview before/after, undo toast)
- `1e28dac` M8.6: clear edit verbs skip the model when only the edit quota is exhausted
- `37e12a3` M8.6: assistant daily quota per plan, rate limit, usage log; pre-push gate
- `ccb8866` HANDOFF.md
- `557e6fb` M8.5: read-only report tools for the assistant and the sales report API
- `0cd4bf5` Fix a4f1177: literal error codes for the audit; formatting
- `a4f1177` M8.4: name normalisation documented and tested; undo refused after a sale
- `0b89596` M8.4 (part 2): catalog via assistant — create_product, update_price; promotions/loyalty later
- `a8a8942` M8.4 (part 1): assistant API — propose, apply once, undo within 15 s
- `6812dad` HANDOFF.md
- `43312b1` M8.2/M8.8: deterministic rules around the model; AI_TIMEOUT_SECONDS
- `0503dcf` HANDOFF.md
- `17559a2` M8.2: Ollama (local) as default assistant provider; one call per request
- `3b45ded` M8.2: httpx is a runtime dependency; guard test for app imports
- `6d71177` M8.1: assistant operation allowlist, guard and fixed Arabic preview
- `60908e7` HANDOFF.md: state after M0.11, M7.8 and M8.1
- `0e28857` M8.2-M8.3 + evals: LLMProvider with Groq default, fake provider, propose pipeline, evals/ai

### هيكل المستودع
```
apps/web/            واجهة React: src/{designer,offline,pages,pos,renderer,lib,i18n}
packages/ui/         مكتبة المكونات (Radix + Tailwind v4) + tokens.css المولّد
packages/brand/      tokens.json (مصدر الألوان)، brand.ts، logo.svg (مؤقت)
packages/config-schema/  tenant-config.schema.json (المصدر الوحيد) + src/types.ts المولّد
services/api/        FastAPI: app/{auth,config_engine,core,db,pos,tenancy,zatca} + migrations/ + tests/
templates/           _base.json, cafe.json, business_types.json
e2e/                 Playwright: tests/*.spec.ts, global-setup.ts, لقطات مرجعية
scripts/             tasks.py وسكربتات التدقيق والتوليد
infra/               docker-compose.yml, api.Dockerfile, web.Dockerfile, nginx.conf
```

### الملفات المحورية
- مخطط الإعدادات: `packages/config-schema/tenant-config.schema.json` → يولّد `packages/config-schema/src/types.ts` و`services/api/app/config_engine/models.py` عبر `python scripts/gen_config_types.py` (لا تعدّل الملفين المولّدين يدويًا).
- التحقق الدلالي وحارس الحقول المقفلة: `services/api/app/config_engine/validate.py`.
- العارض: `apps/web/src/renderer/{fields.tsx,views.tsx,ViewPage.tsx,AppShell.tsx}`.
- المصمّم: `apps/web/src/designer/{ops.ts,store.ts,DesignerPage.tsx}`.
- RLS والترحيلات: `services/api/migrations/versions/0001_core.py` … `0004_zatca.py`، الدور `riwaq_app` بلا تجاوز RLS، `app/db/tenancy.py`.
- الصلاحيات: `services/api/app/core/permissions.py` و`app/core/deps.py` (`require()`، `member()`، `public()`)، فحص `scripts/check_permissions.py`.
- رسائل الخادم العربية: `services/api/app/core/messages.py`، والواجهة: `apps/web/src/i18n/ar.json`.
- المال والضريبة: `services/api/app/pos/money.py` و`apps/web/src/pos/money.ts` (نفس متجهات الاختبار).
- الفوترة: `services/api/app/zatca/{invoice_xml.py,keys.py,simulator.py,service.py}`.
- التدقيق: `scripts/{audit_arabic.py,audit_server_messages.py,brand_sweep.py,check_contrast.py,check_tokens_usage.py,check_rls.py,check_permissions.py,gen_tokens.py,gen_config_types.py}`، و`.gitleaks.toml` + `.gitleaksignore`.

### القرارات خارج نص PRD v1 والانحرافات
القائمة الكاملة بالأسباب في الملحق «الحالة الحرفية للحلقة» (نسخة من `.agent/decisions.md`). أهمها:
- SeaweedFS بدل MinIO (صور MinIO لم تعد قابلة للسحب علنًا).
- منفذ Postgres 55432 بدل 5432.
- TypeScript 6 بدل 7 (typescript-eslint لا يدعم 7).
- `scripts/tasks.py` بديل `make`.
- اختبارات e2e على بناء الإنتاج عبر `vite preview` بعاملين (workers=2) ومهلة توقع 10 ثوانٍ (مع أدلة القياس في `e2e/playwright.config.ts`).
- المبيعات بدون إنترنت تُوقّع للهيئة عند المزامنة لا على الجهاز (WebCrypto لا يدعم secp256k1).
- المسار 8: «ظهوره في الكاشير» اختُبر في نموذج الكيان المخصص لأن الكاشير يبيع المنتجات والحقل على كيان مخصص.
- تاريخ هجري: ICV أم القرى يعطي 17/11/2026 = 7 جمادى الآخرة 1448 هـ (مثال PRD «26 جمادى الأولى» يختلف بشهر).
- إضافة 4 رموز للوضع الداكن ناقصة في PRD، وتغيير `--border-input` إلى `#8F897F` بموافقة المالك.

---

## 5) المحاولات الفاشلة
| ما جُرّب | ما حدث فعلًا | السبب الجذري | الحل |
|---|---|---|---|
| سحب صورة MinIO من Docker Hub وquay.io | `pull access denied` / `401` | الصور لم تعد عامة | SeaweedFS 3.80 |
| تشغيل Postgres على 5432 | `bind: forbidden` | PostgreSQL 17 مثبت مسبقًا على الجهاز | المنفذ 55432 |
| تشغيل API في الحاوية بـ `uv run` | `Permission denied` على `/home/app/.cache/uv` | المستخدم غير الجذري بلا مجلد منزل | تشغيل uvicorn من `.venv` مباشرة |
| typescript-eslint مع TS 7 | خطأ «does not support TS 7.0» | عدم دعم | تثبيت TS 6 |
| قاعدة i18next الافتراضية | لم تلتقط كلمة لاتينية مفردة («Save») | الإعداد الافتراضي يستثني الكلمات المفردة | استبدال `words.exclude` |
| لقطة مرجعية للآيفون | لقطة فارغة | الالتقاط قبل تحميل المسار الكسول | `settle()` ينتظر `h1` |
| تتبعات Playwright في Downloads | `UNKNOWN: open ... trace` | كتابة متوازية في مجلد يفحصه مضاد الفيروسات غالبًا | مجلد النتائج في temp |
| 8 عمّال Playwright | مهلات عشوائية | ضغط Docker + Vite + المتصفحات | العمّال = 2 (قياس: 141/141) |
| `localhost` في وكيل Vite | بطء ~0.5 ث لكل اتصال | `localhost` يُحلّ إلى `::1` أولًا والـ API على IPv4 فقط | `127.0.0.1` |
| قراءة OTP من `docker compose logs` | 1.1–1.8 ث لكل قراءة، مهلات | بطء Docker CLI على ويندوز | صندوق رسائل تطويري عبر Redis |
| خادم Vite التطويري لـ e2e | صفحات عالقة عند تحميل الوحدات | تحويل الوحدات الباردة بالتوازي | بناء الإنتاج + `vite preview` + بوابة جاهزية |
| استعلام Dexie بحقلين | العدد صفر في WebKit فقط | يحتاج فهرسًا مركبًا | `[tenantId+status]` |
| ملف تعريف الارتباط الآمن على http في WebKit | التحديث يرجع 401 | WebKit لا يرسل Secure على http حتى localhost | `COOKIE_SECURE=false` محليًا فقط، والإنتاج يرفض |
| `curl` بنص عربي في Git Bash | نص محفوظ «????» | ترميز وسيطات سطر الأوامر في ويندوز | ليس خللًا في التطبيق (تحقق بعميل Python UTF-8) |
| أمر Bash فيه `$` داخل heredoc | رفض فاحص السلامة | تحليل غير مؤكد | الكتابة بأداة Write |
| خطأ `unable to write .git/objects ... Permission denied` مرة واحدة | الالتزام سليم (`git fsck` نظيف) | السبب غير مثبت (يُرجّح قفل مضاد الفيروسات) | لا شيء مطلوب |
| gitleaks على كلمة مرور اختبار | إنذاران كاذبان | كلمة مرور حرفية في اختبار | استثناء بالبصمة الدقيقة + توليد كلمة المرور |
| ترتيب حقول تصميم القائمة | زر «+ حقل» تحت لوحة الخصائص | تجاوز الصف لعرض العمود | التفاف الصف + `minmax(0,1fr)` |
| مهلة 5 ث في e2e مع 147 اختبارًا | 2–3 إخفاقات WebKit متغيرة | انتقالات صفحات WebKit تحت الضغط (API < 0.6 ث) | مهلة التوقع 10 ث + بند مفتوح لقياس الأداء |
| المسار 13 على WebKit | يحتاج ~60 ث | 20 بيعة ≈ 80 تفاعلًا | `test.slow()` لهذا الاختبار فقط |

---
| Groq كمزوّد افتراضي | لم يُشغّل حقيقيًا أبدًا | سطر `GROQ_API_KEY` غير موجود في `.env` في الفحصين (18 و20 نوفمبر)؛ الملف لم يُحفظ على الأرجح | استبدال المالك بـ Ollama المحلي؛ Groq باقٍ اختياريًا |
| `think=false` على `/v1` في Ollama | تجاهل الخيار وفكّر 147 ث | واجهة التوافق لا تنقل `think` | `/api/chat` الأصلي مع `think=false` (10.3 ث) |
| التقييم مع تشغيل Docker | 8 مهلات من 18، متوسط 45 ث | الذاكرة 7.4 GB؛ 266 MB حرة، النموذج يُبدّل إلى القرص | إيقاف Docker أثناء التقييم (752 MB حرة) |
| تعليمات مشتركة لاستدعاءين (لإعادة استخدام ذاكرة البادئة) | 7/10، والنموذج أجاب بعمليات على مهمة النية | Ollama لم يُعد استخدام البادئة (1779 رمزًا كل مرة) | استدعاء واحد `{intent, ops}` بمخطط JSON |
| قواعد الأنواع بكلمات إنجليزية | 4/10 (`short_text` بدل `plate_sa`) | النموذج الصغير لا يربط «لوحة» بـ plate | قواعد بكلمات عربية → 8/10 ثم 199/204 |
| استدعاء المساعد من حاوية api مع Docker يعمل | «مشغول» مرتين (61.5 ث) | ضغط الذاكرة (173 MB حرة) | لم يُحل — قيد الجهاز؛ المهلة 60 ث كما حدد المالك |
| httpx في حاوية الإنتاج | `ModuleNotFoundError` | كان ضمن اعتماديات التطوير فقط | نُقل إلى الاعتماديات + `test_runtime_deps.py` |
| دفع `a4f1177` | دُفع والفحص والتدقيق فاشلان | الأوامر رُبطت بـ `;` فلم تتوقف عند الفشل (تنسيق ملف اختبار، ورمز خطأ غير حرفي في `AppError`) | أُصلح في `0cd4bf5`؛ الالتزام الآن مربوط بـ `&&` بعد lint وaudit |
| استعلامات التقارير بسلاسل مركّبة | ruff S608 | دمج نص SQL ديناميكي | شرط ثابت `(:all or branch_id = any(:branches))` بمعاملات مربوطة |
| زر المساعد العائم على الجوال | 15 فشلًا في e2e: الزر يغطي «دفع» في شريط الكاشير | `fixed bottom end` فوق شريط سفلي | على الجوال الزر في الترويسة |
| `page.route` على WebKit | 8 إخفاقات | عامل الخدمة (PWA) يرى الطلب قبل `page.route` | `serviceWorkers: 'block'` في ملف اختبار المساعد |
| تأخير ثابت 8 ث في اختبار الإلغاء | فشل مرة تحت حمل الحزمة كاملة | الرد وصل قبل النقر فضُغط «إلغاء» البطاقة | إبقاء الطلب معلّقًا حتى الإلغاء |

## 6) الخطوة التالية
1. **M8.9:** مسارات e2e رقم 10 و11 و12 من PRD 18.2 (راجع نصها في `docs/research/PRD_v1.md`)، ثم `claude-security` على مسارات المساعد (`/api/v1/ai/*`، `/api/v1/reports/*`) — بلا أي فحص ضد خادم حي.
2. **نهاية M8 (طلب المالك):** التشغيل الكامل للتقييم الحقيقي على Ollama (الإصدار `ai-2026-11-20.5`، ≈ 90 دقيقة) + e2e الكامل، والأرقام الحقيقية.
3. M8.7 منجز: `apps/web/src/assistant/` (لوح جانبي/سفلي، انتظار مع عدّاد وإلغاء حقيقي، بطاقة معاينة قبل/بعد، تراجع 15 ث، الحصة، بدون إنترنت، الصوت إن توفر). e2e يعمل على المحوّل الوهمي تلقائيًا عبر `tasks.py test-e2e`.
4. ثم M2.12 وM4.10 وM7.7 وM12.a/b، ثم M9.

**تحذيرات:**
- لا تعدّل `types.ts` و`models.py` المولّدين يدويًا؛ عدّل المخطط ثم شغّل `python scripts/gen_config_types.py`.
- لا تمنح الدور `riwaq_app` أي `UPDATE/DELETE` على `invoices` أو `audit_log` أو `config_versions` أو أعمدة XML الموقّع.
- لا تغيّر قيمة `GOLDEN_HASH` في `services/api/tests/test_zatca.py` إلا إذا غيّرت صيغة XML عمدًا وسجّلت السبب.
- لا تشغّل e2e بأكثر من عاملين على هذا الجهاز.
- لا تكتب «متوافق مع الهيئة» في أي نص.

**ما يحتاجه المالك:**
- لا شيء للمساعد الافتراضي: Ollama محلي بلا مفتاح. للأداء: الجهاز 7.4 GB RAM ويعمل النموذج على المعالج 100%؛ مع Docker تتجاوز الردود 60 ث. Groq اختياري ويحتاج `GROQ_API_KEY` و`AI_PROVIDER=groq`.
- حساب بوابة «فاتورة» وتنزيل حزمة SDK الرسمية (M5.7 وM5.8).
- ملف رمز الريال الرسمي SVG من البنك المركزي (M1.7).
- دمج `dev` في `main` بنفسه عند الرغبة. تحقق: على GitHub يوجد الفرع `dev` فقط؛ `main` موجود محليًا بالالتزام الأولي ولم يُدفع.

---

## ملحق: الحالة الحرفية للحلقة
مجلد `.agent/` غير مرفوع إلى Git، لذا هذه نسخته الحرفية.

### `.agent/state.json`
```json
{ "current_item": "M8.9 (paths 10-12 + claude-security), then end-of-M8 full runs", "cycle": 17, "last_full_suite": "2026-11-20 verify api 233 / web 52 / ui 14; full e2e 200/201 (fixed test passed 3/3 + file 36/36)", "open_items": "see checklist" }
```

### `.agent/checklist.md`
# Checklist (local only — never committed)

## M0 — foundation
| id | item | status |
|---|---|---|
| M0.1 | repo: main (initial commit) + dev branch | منجز بدليل |
| M0.2 | monorepo layout (apps, services, packages, scripts, infra, docs) | منجز بدليل |
| M0.3 | API skeleton: /api/v1/health, Arabic {code,message} errors, Arabic validation handler | منجز بدليل |
| M0.4 | web skeleton: React 19 + Vite, lang=ar dir=rtl, i18n ar.json, no-literal-string + logical-direction lint | منجز بدليل |
| M0.5 | ruff + mypy strict + eslint + tsc wired | منجز بدليل |
| M0.6 | scripts: audit_arabic, audit_server_messages, brand_sweep, check_contrast | منجز بدليل |
| M0.7 | Makefile + scripts/tasks.py (make not installed locally) | منجز بدليل |
| M0.8 | Docker Compose (postgres16, redis7, s3, api, web) — `make dev` runs | منجز بدليل |
| M0.9 | gitleaks in `make audit` (pinned Docker image) | منجز بدليل |
| M0.10 | contrast: zero failures | منجز بدليل |
| M0.11 | save PRD as docs/research/PRD_v1.md | منجز بدليل (2026-11-18، نسخة المالك المرفقة) |
| M0.12 | local gate: .githooks/pre-push runs verify (lint+audit+API+web) | منجز بدليل (37e12a3; blocked a planted failure) |
| M0.13a | scripts: check_tokens_usage | منجز بدليل |
| M0.13b | scripts: check_rls, check_permissions | منجز بدليل |

## M1 — identity
| id | item | status |
|---|---|---|
| M1.1 | tokens.css generated from tokens.json (light/dark/auto, reduced motion) + sync check | منجز بدليل |
| M1.2 | self-hosted fonts (Plex Arabic 400-700, Readex 600), 0 external requests | منجز بدليل |
| M1.3 | packages/ui: Button, IconButton, TextField, Money, Chip, Card, Skeleton, EmptyState, Dialog, illustrations | منجز بدليل |
| M1.4 | /_design gallery + theme switcher | منجز بدليل (حماية platform_admin في M2) |
| M1.5 | dark mode complete token set + contrast 0 failures | منجز بدليل |
| M1.6 | Playwright: arabic, axe light+dark, keyboard, zoom 130%, visual baselines (6 devices, chromium+webkit) | منجز بدليل |
| M1.7 | official riyal symbol SVG (U+20C1) | مفتوح — يحتاج ملف SAMA الرسمي؛ حاليًا «ر.س» |
| M1.8 | WebKit/Windows renders tanween in «جارٍ» offset | مفتوح — تحقق على آيفون حقيقي |
| M1.9 | Toast, Tabs, Select, Table, BottomSheet components | مفتوح — تُبنى مع أول شاشة تحتاجها (M2-M4) |

## M2 — auth, tenancy, permissions
| id | item | status |
|---|---|---|
| M2.1 | DB layer: Alembic, owner vs riwaq_app (nosuperuser, nobypassrls, owns nothing) | منجز بدليل |
| M2.2 | tenant tables FORCE RLS + policy; platform tables named; audit_log append-only | منجز بدليل (mutation test: weakening policy fails 3 tests) |
| M2.3 | auth: OTP (hashed, expiry, attempts), password Argon2id, JWT 15m, refresh rotation + family revoke, CSRF header | منجز بدليل |
| M2.4 | tenant context per request (SET LOCAL), suspended tenant refused | منجز بدليل |
| M2.5 | permissions: fixed list, 5 system roles (locked), custom roles, can()/require(), last-owner guard | منجز بدليل |
| M2.6 | audit log writes, rate limits (Redis, tested on real Redis), check_permissions | منجز بدليل |
| M2.7 | web: login (OTP), onboarding (business type), home shell, session restore via cookie | منجز بدليل |
| M2.8 | PIN quick-switch for cashiers + idle lock (PRD 8.4) | مفتوح — مع الكاشير M4 |
| M2.9 | manager PIN approval for discounts/refunds (PRD 8.4) | مفتوح — M4 |
| M2.10 | owner 2FA optional, platform_admin 2FA mandatory (PRD 16) | مفتوح — M16 |
| M2.11 | /_design guard for platform_admin | مفتوح — M16 (dev-only build until then) |
| M2.12 | users with memberships but token without tenant are sent to onboarding, not tenant chooser | مفتوح — إصلاح صغير |

## M3 — config engine
| id | item | status |
|---|---|---|
| M3.1 | JSON Schema single source + generated TS/Pydantic + drift check in audit | منجز بدليل |
| M3.2 | semantic validation (refs, kanban/calendar/metrics, options, limits 1MB) + locked/type-change guard | منجز بدليل (17 tests) |
| M3.3 | storage: tenant_configs, config_versions (immutable), RLS; draft/publish/diff/versions/restore/reset API | منجز بدليل |
| M3.4 | records for custom entities, per-type validation, Arabic field errors, relations, cursor pages | منجز بدليل |
| M3.5 | renderer: 22 field inputs/displays x 6 views, matrix test; config-driven nav + view pages | منجز بدليل (24 web tests, e2e) |
| M3.6 | cafe template at signup; _base fallback | منجز بدليل |
| M3.7 | image/file uploads to S3 (inputs accept URLs for now) | مفتوح — مع وحدة الملفات |
| M3.8 | core entities (product/customer/invoice) data APIs; attrs-based has_data | مفتوح — M4 |
| M3.9 | field-level view_roles/edit_roles enforced in API and renderer | مفتوح |
| M3.10 | intermittent e2e slowness | منجز بدليل — IPv6 localhost fallback + parallel browser load; 141/141 at 2 workers |

## M4 — catalog, cashier, payments, receipt, shifts, basic stock
| id | item | status |
|---|---|---|
| M4.1 | VAT/money engine (halalas, qty thousandths, bp, per-line half-up), TS port with shared vectors | منجز بدليل |
| M4.2 | migration 0003, RLS forced, append-only invoices/payments/refunds/stock/cash movements | منجز بدليل |
| M4.3 | catalog API + template sample catalog + delete samples | منجز بدليل |
| M4.4 | sales (idempotent, DB prices, split pay, change), simplified invoice, refunds -> credit note, shifts + report | منجز بدليل (11 API tests) |
| M4.5 | cashier UI (grid/cart/pay/receipt/refund/close), Arabic search normalization, 80mm print, phone 3-tap bar | منجز بدليل |
| M4.6 | e2e paths 1, 14, 15 on 6 devices | منجز بدليل |
| M4.7 | modifiers/variants, order types UI, hold/resume order, tables, customer attach, discounts UI, barcode scanner input | مفتوح — M4b/M10 |
| M4.8 | PIN quick switch, manager PIN approvals (8.4), training mode, keyboard shortcuts F2/F9, customer display | مفتوح |
| M4.9 | product management screens (create/edit/categories/bulk/Excel import) | مفتوح |
| M4.10 | tenant setting UI for prices_include_vat; VAT/CR entry in onboarding | مفتوح |

## M5 — ZATCA e-invoicing
| id | item | status |
|---|---|---|
| M5.1 | EGS key, CSR (ZATCA fields), AES-GCM encrypted key | منجز بدليل |
| M5.2 | UBL 2.1 simplified invoice + credit note | منجز بدليل |
| M5.3 | hash (c14n, stripped), ICV, PIH chain from ZATCA initial constant | منجز بدليل |
| M5.4 | ECDSA + XAdES, QR TLV 1-9 on receipt | منجز بدليل |
| M5.5 | local simulator + golden hash | منجز بدليل |
| M5.6 | signing in sale/refund transaction, immutable signed XML (column grants), report + health, VAT profile | منجز بدليل |
| M5.7 | official ZATCA SDK validation of golden samples | محظور — يحتاج تنزيل SDK من بوابة فاتورة (المالك) |
| M5.8 | real onboarding (OTP -> compliance CSID -> production CSID) + sandbox adapter | محظور — يحتاج بيانات المالك في بوابة فاتورة |
| M5.9 | zero-rated/exempt lines need product exemption reason (no invented codes) | مفتوح |
| M5.10 | standard B2B invoices with clearance; arq retry worker; 24h warning tested with time travel | مفتوح |
| M5.11 | offline signing on device (M6) | مفتوح — M6 |

## M6 — offline cashier
| id | item | status |
|---|---|---|
| M6.1 | API occurred_at for offline sales (bounded: <= now+2m, >= now-7d) | منجز بدليل |
| M6.2 | PWA: Arabic manifest, service worker precache, API never cached | منجز بدليل |
| M6.3 | Dexie cache (catalog, shift) + outbox with idempotency keys, ordered flush, review list | منجز بدليل (5 unit tests) |
| M6.4 | connection status bar, provisional receipt, send now, auto-sync on reconnect and every 15s | منجز بدليل |
| M6.5 | e2e path 13: 20 offline sales -> exactly 20 synced, totals match, 6 devices | منجز بدليل |
| M6.6 | on-device ZATCA signing offline (WebCrypto lacks secp256k1) — sales signed at sync | مفتوح (M5.11) |
| M6.7 | offline stock deltas display, conflict list for deleted products, offline config cache | مفتوح |

## M7 — no-code designer
| id | item | status |
|---|---|---|
| M7.1 | pure designer operations (add/rename/hide/delete/restore/duplicate/move fields; add/rename/hide/delete/restore screens; nav order) | منجز بدليل (12 tests) |
| M7.2 | 30-day recycle bin: restore in UI, server purge on save | منجز بدليل |
| M7.3 | unlimited undo/redo (+Ctrl+Z/Ctrl+Shift+Z), unsaved-changes guard | منجز بدليل |
| M7.4 | designer screen: library / canvas (dnd-kit + keyboard buttons) / properties, live preview | منجز بدليل |
| M7.5 | publish with Arabic change list, versions + restore, reset to template, conflict + validation problems shown | منجز بدليل |
| M7.6 | e2e paths 8 and 9 on 6 devices | منجز بدليل |
| M7.7 | designer: POS layout, receipt layout, storefront colors, home metrics, module toggles, screen templates gallery, device preview frames | مفتوح |
| M7.8 | security review at end of M7 (PRD 5.3) | منجز بدليل (مراجعة مركّزة يدوية؛ ثغرة storage/core أُصلحت باختبارين) — الفحص الآلي الشامل يبقى في M18 |

## M8 — AI assistant (PRD 10)
| id | item | status |
|---|---|---|
| M8.1 | allowlisted ops (16 names, strict models), apply to draft copy, guard (locked/invoices) with fixed PRD 10.4 texts, fixed-template Arabic preview | منجز بدليل (21 tests) — catalog ops parsed only, executed in M8.4 |
| M8.2 | LLMProvider: Ollama default (native /api/chat, think=false, schema format, 60 s), Groq optional, fake for CI; unreachable->«غير مفعّل»، timeout/429->«مشغول»، invalid x2->«لم أفهم» | منجز بدليل (unit + live eval a5) |
| M8.3 | intent classifier (config/catalog/reports/help/out_of_scope + forbidden_roles/invoices); PII stripping; tenant content wrapped as untrusted data | منجز بدليل (fake) |
| M8.4 | API: propose -> apply -> undo 15s; config ops + create_product/update_price | منجز بدليل (a8a8942, 0b89596; 14 API tests) |
| M12.a | assistant create_promotion (needs promotions module) — currently answered «هذه الميزة ستتوفر بعد تفعيل وحدة العروض والولاء.» | مفتوح — M12 |
| M12.b | assistant update_loyalty_rule (needs loyalty module) — same fixed answer | مفتوح — M12 |
| M8.5 | read-only report tools + «المصدر: …»; reports.financial; branches; Riyadh periods | منجز بدليل (557e6fb, 7 tests) — real-model eval of report routing at end of M8 |
| M8.6 | daily quota per plan (data), Riyadh reset, rate limit, usage log, remaining | منجز بدليل (37e12a3, 9 tests) |
| M8.7 | assistant UI (panel/sheet, waiting+cancel, preview before/after, undo toast, quota, offline, voice, a11y) | منجز بدليل (84f05fd; e2e 36/36 on 6 devices; full e2e 200/201 then fix) |
| M8.8 | evals/ai 204 + injection 18 | جزئي — fake 204/204 + 18/18; Ollama full a5: 199/204 + 17/18; after fixes targeted a6: 25/25 + 1/1. Full re-run once at end of M8 |
| M8.9 | e2e paths 10, 11, 12 + claude-security on assistant routes | مفتوح |

## M9–M18
Each milestone is broken into items at its start (PRD 5.1). Headlines per PRD section 19.
M1 هوية · M2 مصادقة ومستأجرون وRLS · M3 محرك الإعدادات · M4 كاشير · M5 هيئة الزكاة · M6 بدون إنترنت ·
M7 المصمّم · M8 المساعد · M9 القوالب · M10 المطبخ والطاولات · M11 مخزون متقدم · M12 ولاء ·
M13 المنيو العام · M14 تقارير · M15 الموقع التسويقي · M16 اشتراك المنصة · M17 الأجهزة · M18 تلميع

| M18.x | profile WebKit route transitions under load (e2e expect timeout raised to 10s with evidence) | مفتوح |

### `.agent/decisions.md`
# Decisions (local)

1. 2026-11-17 — Repo created at Downloads/riwaq (owner choice). No remote yet; push of `dev` waits for owner to add one.
2. Re-initialised the repo once before any push so the initial commit uses the owner's global git identity. `.gitattributes` (LF) added to main's initial commit alongside README/.gitignore.
3. `make` is not installed on this Windows machine → Makefile delegates to `scripts/tasks.py`, runnable directly with Python.
4. pnpm is run via `npx pnpm@9.15.9` (corepack's pnpm shim is broken locally). `packageManager` pinned.
5. TypeScript pinned to 6.x: typescript-eslint 8 does not support TS 7 (verified error output).
6. brand_sweep stores its pattern base64-encoded so the script doesn't flag itself (no exclusion needed).
7. Tasks that don't exist yet (`test-e2e`, `seed`, evals step in `test-all`) exit non-zero with "NOT IMPLEMENTED" rather than being skipped.
8. PRD conflict found: `--border-input #CFC8BC` measures 1.45–1.66:1 against bg/surface, while PRD 6.3 requires 3:1 for input borders. Gray-500 `#8F897F` passes (3.02–3.47). Token left unchanged pending owner decision (PRD 3.6: explicit conflict).
9. 2026-11-17 — Owner approved --border-input #8F897F (gray-500); contrast audit now 0 failures.
10. 2026-11-18 — MinIO images are no longer publicly pullable (Docker Hub denied, quay.io 401) → local S3 is SeaweedFS 3.80 (Apache-2.0). App code talks S3 API only.
11. Docker Postgres host port 55432 (a native PostgreSQL 17 service already owns 5432 on this machine; left untouched).
12. gitleaks runs from pinned image zricethezav/gitleaks:v8.24.3; verified it catches a planted token.
13. Dark mode was missing 4 tokens in the PRD (border-input, primary-pressed, primary-tint, accent-text) → added #7A828A, #6CC4B5, #123330, #E2B65C (all pass AA). check_contrast now fails on missing dark tokens.
14. i18n lint: plugin default skipped single Latin words → words.exclude replaced; attributes limited to visible ones.
15. Playwright artifacts → OS temp dir (parallel trace writes in Downloads failed with UNKNOWN open). Device selection via tags+grepInvert, no skip().
16. Visual baselines (e2e/tests/*-snapshots) are committed as test fixtures, per OS/browser; they're not "screenshots" in the PRD 4.8 sense.
17. test-web excludes e2e (parallel run starved WebKit → axe timeouts). Timeouts not raised.
18. /_design only in dev builds until M2 adds the platform_admin guard.
19. 2026-11-18 — Platform tables without tenant_id: tenants, users, refresh_tokens, otp_codes. Login tenant lookup via one SECURITY DEFINER function (owner/superuser) instead of RLS bypass.
20. Access token in memory only; refresh in HttpOnly cookie path /api/v1/auth; CSRF = required custom header X-Riwaq-CSRF.
21. COOKIE_SECURE=false allowed only for local http dev (WebKit doesn't send Secure cookies over http even on localhost — proven: refresh 200 in Chromium, 401 in WebKit). Settings refuse prod without it.
22. FastAPI 0.163 keeps included routers wrapped: route audit uses fastapi.routing.iter_route_contexts. Depends(scope="function") so the tenant transaction commits before the response.
23. Playwright workers pinned to 4 (default 8 starved Docker+Vite+browsers: timeouts, file errors; 2 and 4 both passed 75/75).
24. gitleaks: 2 false positives (made-up test password, commit 06a0808) suppressed by exact fingerprint in .gitleaksignore; test now generates the password. History not rewritten.
25. curl in Git Bash sends Arabic argv in the ANSI code page ('?'); not an app bug (UTF-8 round-trip verified with Python client).
26. 2026-11-18 — Hijri dates use ICU Umm al-Qura: 17/11/2026 = 7 جمادى الآخرة 1448 هـ. The PRD's example (26 جمادى الأولى) is off by a month; owner may verify.
27. Config codegen: datamodel-code-generator (MIT) + json-schema-to-typescript (MIT); list items inline the Key pattern so generated Python uses plain str.
28. System roles' permissions resolved from code at request time (stored copy ignored) so new permissions reach existing tenants.
29. E2E runs against a production build via vite preview (PRD 3.3); the dev server stalled on parallel cold module loads (trace evidence). /_design included in the e2e build via VITE_DESIGN_GALLERY=1 only.
30. Dev-only SMS inbox GET /api/v1/dev/sms/{phone} (Redis, 5-min TTL) for e2e OTP; 404 outside ENV=dev (tested). Reading docker logs cost 1.1-1.8s per poll.
31. Records with storage=records only in M3; core entities show an honest empty state until M4.
32. M4 money: qty in thousandths (weights), tax in basis points, per-line VAT half-up; invoice totals = sum of lines (ZATCA rounding checks in M5).
33. Invoice numbers: per-branch sequence via invoice_counters upsert (credit notes share the sequence). ZATCA ICV/PIH chain per device comes in M5.
34. Cash refunds recorded as cash_movements 'out' with reason prefix 'refund:' so the shift's expected cash includes them.
35. Phone cart bar has its own «دفع» so a one-product sale is 3 taps on phones (was 4).
36. Arabic plurals via i18next (_zero/_one/_two/_few/_many/_other).
37. A transient 'unable to write .git/objects ... Permission denied' appeared once during commit; fsck clean, object present — likely AV lock on Downloads.
38. E2E: proxy/API targets 127.0.0.1 (localhost resolves ::1 first: 481ms vs 15ms cold). Readiness gate in global-setup. Workers default 2: 141/141 at 2; 3-4 workers gave 2-17 load timeouts at varying steps (API measured <0.6s at 8 concurrent signups).
39. ZATCA: signature = ECDSA-SHA256 over the raw invoice-hash bytes; cert/signed-props digests = base64(hex(sha256)); C14N 1.0 via lxml (equivalent here to 1.1). To be confirmed by the official SDK (M5.7).
40. Without a VAT number, invoices are recorded 'not_registered' and not signed; health checks tenant VAT, not just documents.
41. Home card wording per PRD 2.2: «… قيد الاعتماد»; never «متوافق مع الهيئة».
42. QR rendered black on white (scanner reliability, also in dark mode).
43. E2E expect timeout 10s (test timeout unchanged 30s) — evidence in config comment; profiling tracked.
44. Offline sales are signed at sync time (server-side); order keeps device time (occurred_at). On-device secp256k1 signing deferred (WebCrypto lacks the curve).
45. Dexie multi-field queries use a compound index [tenantId+status]; without it WebKit returned no counts (proven: fixed the iPad/WebKit path-13 failures).
46. Path 13 uses test.slow(): 20 offline sales take ~60s on WebKit (~30s Chromium); measured.
47. Designer field/screen keys are generated ASCII (f_xxxxxx, v_xxxxxx); labels are Arabic.
48. New fields are appended to the last section of every form screen of that entity (otherwise invisible where data is entered — found by e2e path 8).
49. Path 8's "appears in the cashier" is checked in the entity's form screen (the cashier sells products; this field is on a custom entity).

50. 2026-11-18 — M7.8 done before M8 (assistant edits the same config). Focused manual review of config/designer surface (claude-security full scan deferred to M18 for cost). Finding: check_change allowed entity storage flips (core<->records) and inventing/removing core entities -> records API could hold 'invoice'/'product' rows. Fixed with STORAGE_CHANGE / CORE_ENTITY guard. Reviewed and OK: Receipt QR innerHTML (segno SVG from base64 only), nginx default 1MB body, every route has access level, restore/reset go through check_change.
51. M8.1 — Assistant guard: PRD 10.4 locked-field text is VAT-specific; used verbatim for vat_number and a same-shape generic text («لا أستطيع حذف حقل «…» لأنه مطلوب في النظام…») for other locked fields. Invoice entity: assistant may only hide fields (no add/rename/remove) -> «لا أستطيع تعديل الفواتير الصادرة…». Type and locked are not editable attributes in update_field (rejected at parse).
52. M8.1 — Assistant-created keys: f_/v_/e_ + 6 hex (as designer); select option values o_1..o_n; new entity gets list (in nav) + form views. update_label limited to existing entity/view keys so the preview never shows Latin keys.
53. 2026-11-18 — Owner chose Groq as default assistant provider (OpenAI-compatible, https://api.groq.com/openai/v1). Defaults: intent llama-3.1-8b-instant, ops meta-llama/llama-4-scout-17b-16e-instruct (JSON mode); overridable via GROQ_INTENT_MODEL / GROQ_OPS_MODEL. <think> blocks stripped so Qwen3 can be swapped in.
54. The fake receives the config through a `context` argument the HTTP adapter ignores: the real provider only ever sees tenant_summary() (keys + labels, no invoice entity, no records), wrapped in <tenant_data> with < > neutralised.
55. Eval cases are generated by evals/ai/build_cases.py with expectations written explicitly (not derived from the fake). The fake is rule-based and was fixed (not the expectations) when it failed 26 cases on first run: normalized forms علي/الي, exact-before-contains label lookup, «تواريخ الصلاحية» no longer read as a permissions request.
56. Intent «forbidden_roles/forbidden_invoices» added so those requests get the fixed PRD 10.4 texts; no keyword pre-filter in front of the real model, so the real injection score measures the model + structural guard honestly.
57. 2026-11-20 — Owner replaced Groq with local Ollama (qwen3.5:4b) as default. Groq kept, optional (AI_PROVIDER=groq); never received a key (GROQ_API_KEY line absent from .env both times checked), so it was never run live.
58. One model call per request returning {intent, ops} instead of the PRD 10.2 separate cheap classifier: with one local model on CPU, two calls doubled latency and Ollama did not reuse the prompt prefix (1779 prompt tokens every call, measured). Revisit when a separate small model is available.
59. httpx moved from dev to runtime dependencies (production image could not import app.ai.provider); test_runtime_deps.py guards this.
60. Machine limit: 7.4 GB RAM. With Docker running, Ollama answers exceed the 60 s timeout (container check: busy at 61.5 s, 173 MB free). Timeout left at owner's 60 s.
61. Owner: plate rule server-side; owner wrote «plate_number» but the schema type is plate_sa (no such type plate_number) -> plate_sa.
62. Owner: exact forbidden phrases checked before the model (list in assistant.FORBIDDEN_PHRASES); single words not blocked (tests).
63. Help topics fixed list; button only to existing routes (/designer, /pos, /pos/close). staff/printer/branches/credit_note have no screen yet -> no button.
64. Owner: c174 = help -> /designer; c183 = update_loyalty_rule (catalog op, returned not applied). Eval expectations updated by owner decision, recorded in build_cases.py.
65. AI_TIMEOUT_SECONDS default 60; dev Compose 120 (measured cold 61.4 s from container).
66. Owner 2026-11-20: catalog via assistant = products and prices only; promotions/loyalty recognised -> fixed «ستتوفر بعد تفعيل وحدة العروض والولاء», tracked as M12.a/M12.b.
67. Product names resolved exactly, else one containing match; duplicates/ambiguity refused (no guessing). Assistant catalog apply needs ai.use only (same as config apply, PRD 10.1).
68. Product-name rule (owner): exact normalised key wins; single containing match only if no exact; real duplicates refused.
69. Undo of an assistant-created product refused once in order_items (AI_PRODUCT_SOLD).
70. Reports: low_stock answer ends «المصدر: تقرير المخزون {اليوم}» (not «تقرير المبيعات») because it is stock, not sales; low stock = tracked products with <= 5 units (all allowed branches).
71. Process slip: a4f1177 pushed with lint/audit failing (commands joined with ';'). From now on: commit chained with '&&' after lint and audit.
72. Gate is pre-push (owner) via committed .githooks + core.hooksPath (`tasks.py hooks`, run by setup); never --no-verify.
73. M8.6 buckets: edit = preview/catalog/unavailable results; question = everything else the model answered (reports, help, refusals, unclear). busy/disabled not counted (logged kind=error). The intent is only known after the model call, so the model is skipped only when BOTH buckets are exhausted; with only edits exhausted, an edit request still costs one model call and then gets the quota message (counted nowhere).
74. Question limit 100/day for both plans (owner: «مثلًا 100»); editable in the plans table. Rate limit 6/min/user, fixed minute window.
75. Phones: assistant button in the header (icon, accessible name «اسأل رِواق»), not floating — it covered the POS «دفع» bar (proven by e2e).
76. «قبل/بعد» = server-computed visible fields of touched entities, menu, enabled modules (not a rendered screen preview).
77. e2e: AI_PROVIDER=fake (refused when ENV=prod); tasks.py test-e2e recreates the api container with fake and restores after. Cancel/quota e2e use page.route stubs; serviceWorkers blocked in that spec (WebKit).

### آخر دليل لكل مرحلة (من سجل الالتزامات)
آخر الأدلة مسجّلة في رسائل الالتزام لكل مرحلة (قسم «Verified» في كل رسالة). `.agent/evidence.md` لم يُحدَّث لـ M1–M7 (الأدلة في رسائل الالتزام فقط)؛ أدلة M0.11 وM7.8 وM8.1 مسجّلة فيه منذ هذه الجلسة.

## ملحق: المهارات المستخدمة
- استُخدمت منهجيًا (تطبيق يدوي لمنهجيتها دون استدعاء المهارة نفسها): الاختبار أولًا، التصحيح المنهجي بفرضية واحدة، التحقق قبل الإعلان، ممارسات Playwright (محددات بالدور والاسم العربي).
- لم تُستدعَ عبر أداة المهارات في هذه الجلسة: `superpowers:*`، `uxkin:no-ui-slop`، `audit-suite:make-interfaces-feel-better`، `ui-ux-behaves:*`، `dataviz`، `design-drift:check`، `qa-bug-hunter:hunt`، `review-council`، `claude-security`، `agent-protocols:code-simplify`. كلها كانت متاحة في البيئة لكنها لم تُستخدم — يُوصى باستخدامها في الجلسات القادمة حسب القسم 5 من PRD v1.
- لم تُستخدم الممنوعة: `pith:*`، `project-scaffolder:*`، `loop-and-gate-foundation:*`، `posthog:*`، `brightdata-plugin:*`.
