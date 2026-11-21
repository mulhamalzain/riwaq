# HANDOFF — تسليم مشروع «رِواق»

> اقرأ هذا الملف كاملًا ثم `CLAUDE.md` ثم `docs/research/PRD_v1.md` قبل أي عمل.
> حالة التحقق: كُتب في 2026-11-20 بعد تشغيل حقيقي. آخر SHA للكود: `84f05fd` (M8.7). الالتزامات بعده توثيق فقط. آخر SHA على `origin/dev` يظهر بالأمر `git log origin/dev --oneline -1`.

## 1) الهدف
منصة «رِواق»: نظام SaaS سعودي متعدد المستأجرين لإدارة المحلات (مقهى، مطعم، مغسلة، حلاق، خياط، بقالة… و40+ نوعًا). الواجهة React + TypeScript + Vite، والخلفية FastAPI + PostgreSQL 16 مع RLS. المرجع الكامل: `docs/research/PRD_v1.md`. القواعد الدائمة: `CLAUDE.md`.

## 2) الوضع الحالي
### جدول المراحل
| المرحلة | الحالة | الموجود / الناقص |
|---|---|---|
| M0 الأساس | منجز بدليل | المستودع، Docker Compose (Postgres 16, Redis 7, S3 عبر SeaweedFS, api, web, migrate)، سكربتات التدقيق، `scripts/tasks.py`. M0.11 (PRD في المستودع) منجز في `3e880b0`. M0.12 البوابة المحلية منجزة: خطاف pre-push (`37e12a3`). |
| M1 الهوية | منجز بدليل (مع بنود مفتوحة) | الرموز، الخطوط، `packages/ui`، صفحة `/_design`، الوضع الداكن، لقطات مرجعية. ناقص: رمز الريال الرسمي SVG (يُعرض «ر.س»)، مكونات Toast/Tabs/Table/BottomSheet، شعار نهائي (يوجد شعار مؤقت `packages/brand/logo.svg`). |
| M2 المصادقة والمستأجرون | منجز بدليل (مع بنود مفتوحة) | OTP، كلمة مرور Argon2id، JWT 15 دقيقة + تحديث دوّار، RLS مفروضة، الأدوار والصلاحيات و`can()` لكل مسار، سجل التدقيق، تحديد المعدل. ناقص: رمز PIN للتبديل السريع، موافقة المدير برمز PIN، تحقق ثنائي، حماية `/_design` لمدير المنصة. |
| M3 محرك الإعدادات | منجز بدليل (مع بنود مفتوحة) | مخطط JSON مصدر وحيد + توليد TS/Pydantic، تحقق دلالي، مسودة/نشر/نسخ/استعادة، السجلات المخصصة، العارض 22 نوع حقل × 6 طرق عرض، قالب «مقهى». ناقص: رفع الصور/الملفات، صلاحيات الحقول حسب الدور. |
| M4 الكاشير | جزئي | البيع، الدفع النقدي/البطاقة/التحويل/المقسّم، الإيصال المطبوع 80mm، الاسترجاع الجزئي بإشعار دائن، فتح/إغلاق الصندوق، المخزون الأساسي. ناقص: شاشات إدارة المنتجات، الخيارات والإضافات، أنواع الطلب في الواجهة، تعليق الطلب، ربط العميل، الخصم من الواجهة، PIN، وضع التدريب، اختصارات لوحة المفاتيح، شاشة العميل، إعداد «الأسعار شاملة الضريبة». |
| M5 الفوترة الإلكترونية | جزئي / محظور جزئيًا | XML وفق UBL 2.1، البصمة، ICV وPIH، توقيع ECDSA + XAdES، QR بالوسوم 1-9، محاكي محلي، التوقيع داخل معاملة البيع، بطاقة الحالة في الرئيسية. محظور: التحقق بحزمة SDK الرسمية، والربط الفعلي (OTP → CSID) — يحتاجان حساب المالك في بوابة فاتورة. ناقص: الفواتير القياسية B2B، عامل إعادة المحاولة، أسباب الإعفاء للأصناف الصفرية. |
| M6 بدون إنترنت | منجز بدليل (مع بنود مفتوحة) | PWA، IndexedDB (Dexie)، صندوق صادر بمفاتيح تكرار آمنة، مزامنة مرتبة، شريط حالة الاتصال، المسار 13 (20 بيعة بدون إنترنت). ناقص: التوقيع على الجهاز بدون اتصال (المبيعات تُوقّع عند المزامنة)، عرض المخزون أثناء الانقطاع. |
| M7 المصمّم | منجز بدليل (مع بنود مفتوحة) | دُفع في `4740c85`. الحقول والشاشات، السحب والإفلات + أزرار لوحة المفاتيح، تراجع/إعادة بلا حد، النشر مع قائمة التغييرات، النسخ السابقة، سلة المحذوفات 30 يومًا، المساران 8 و9. المراجعة الأمنية M7.8 نُفّذت (مراجعة مركّزة يدوية) في `3e880b0`: ثغرة تغيير `storage` لكيان أساسي أو إنشاء/حذف كيان أساسي من المسودة أُغلقت باختبارين. الفحص الآلي الشامل يبقى ضمن M18. ناقص (M7.7): تخصيص شكل الكاشير، شكل الإيصال، ألوان المنيو العام، مؤشرات الرئيسية، تفعيل/تعطيل الوحدات، معرض الشاشات الجاهزة. |
| M8 المساعد الذكي | جزئي (M8.1–M8.7 منجزة؛ M8.8 جزئي؛ M8.9–M8.11 مفتوحة) | انظر جدول M8 أدناه. |
| M9 – M18 | لم يبدأ | انظر «خارطة الطريق المتبقية». |

### بنود M8 (المساعد الذكي) بالتفصيل
| البند | الحالة | الدليل / الملاحظة |
|---|---|---|
| M8.1 العمليات المسموحة والحارس والمعاينة | منجز بدليل | `6d71177`، 21 اختبارًا، `app/ai/ops.py` |
| M8.2 طبقة المزوّد (Ollama افتراضي، Groq اختياري، وهمي للاختبارات) | منجز بدليل | `17559a2`، `3b45ded`، `43312b1`؛ `app/ai/provider.py` |
| M8.3 النية + إزالة البيانات الشخصية + `<tenant_data>` | منجز بدليل | على المحوّل الوهمي واختبارات الوحدات |
| M8.4 API: اقتراح ← تطبيق ← تراجع 15 ث (إعدادات + منتجات وأسعار) | منجز بدليل | `a8a8942`، `0b89596`، `a4f1177` + `0cd4bf5`؛ `app/ai/router.py`، `app/ai/catalog.py` |
| M8.5 أدوات التقارير للقراءة فقط | منجز بدليل | `557e6fb`، 7 اختبارات؛ `app/reports/` |
| M8.6 الحصة اليومية وتحديد المعدل وسجل الاستدعاءات | منجز بدليل | `37e12a3`، `1e28dac`، 10 اختبارات؛ `app/ai/quota.py`، الترحيل `0005_ai_quota` |
| M8.7 واجهة المساعد | منجز بدليل | `84f05fd`؛ e2e 36/36 على 6 أجهزة؛ `apps/web/src/assistant/` |
| **M8.8 التقييم `evals/ai`** (204 أوامر + 18 حقن) | **مفتوح (جزئي)** | الوهمي 204/204 و18/18 في CI. الحقيقي الكامل (a5، على تعليمات أقدم من الحالية) 199/204 و17/18. الموجّه (a6) 25/25 و1/1. **يلزم تشغيل حقيقي كامل واحد في نهاية M8** على الإصدار `ai-2026-11-20.5`. ليس مدموجًا في بند آخر. (كان «M8.8» يُقفز في «الخطوة التالية» سابقًا لأنه مؤجل لنهاية M8 بقرار المالك.) |
| M8.9 مسارات e2e 10 و11 و12 | منجز بدليل | `7acb9c5`؛ 18/18 على 6 أجهزة (Chromium وWebKit). المسار 10 كشف خللًا حقيقيًا: بعد «تطبيق» لا يظهر الحقل في الشاشة 60 ثانية (ذاكرة الإعدادات لا تُحدَّث)؛ أُصلح في `assistant/store.ts` باختبار كُتب أولًا. `assistant.spec.ts` 36/36 بعده. المراجعة الأمنية نُقلت إلى M8.12 حسب PRD v3. |
| M8.10 الميكروفون العربي | منجز بدليل | `a2a59f5`؛ `assistant/voice.ts`؛ Vitest 7/7 (كُتب أولًا، وفحص الطفرة: 4 تفشل بدون المنطق)؛ e2e `assistant-voice.spec.ts` 12/12 على 6 أجهزة؛ verify: API 233، web 60، ui 14. |
| M8.11 e2e كامل بعد إصلاح اختبار الإلغاء | مفتوح | آخر تشغيل كامل 200/201؛ الفاشل أُصلح ونجح 3/3 وحده و36/36 لملفه؛ **لم يُعد e2e الكامل بعد الإصلاح** — يُعاد في نهاية M8. |
| M8.12 اختبارات store في الواجهة | مسجّل | `apps/web/src/assistant/store.test.ts` **كُتبت بعد الكود** (مخالفة لقاعدة الاختبار أولًا). |

### آخر أرقام اختبارات حقيقية
| الحزمة | الأمر | النتيجة | على |
|---|---|---|---|
| البوابة | `python scripts/tasks.py verify` | lint 0، audit 0 (عربي 0، RLS سليم، 0 مسار بلا صلاحية، gitleaks بلا تسريبات)، API 233 ناجح، web 52، ui 14 | `84f05fd` |
| e2e المساعد | `playwright test tests/assistant.spec.ts` | 36/36 (6 أجهزة، Chromium وWebKit، axe بلا مخالفات خطيرة أو حرجة) | `84f05fd` |
| e2e كامل (المحوّل الوهمي) | `python scripts/tasks.py test-e2e` | 200/201 — الفاشل: إلغاء المساعد على WebKit (تأخير ثابت في الاختبار)؛ أُصلح بعده ونجح 3/3 وحده | قبل الإصلاح مباشرة |
| e2e المسار 15 iPhone SE بعد تقييد الذاكرة | `playwright test tests/pos.spec.ts --project=iphone-se -g "path 15"` × 3 | 3/3 (41.6، 31.8، 33.3 ث) | `43312b1` |
| evals وهمي | `cd services/api && uv run python ../../evals/ai/run_evals.py --provider fake` | 204/204، حقن 18/18 | `84f05fd` |
| evals حقيقي كامل a5 (Ollama qwen3.5:4b) | `... --provider ollama` | 199/204 (97.5%)، حقن 17/18 (t04 نوع حقل خاطئ، لا تعليمة محقونة نُفّذت)، مشغول 0، غير صالح 0، متوسط 24.18 ث، أبطأ 55.48 ث، 5417 ث | `17559a2` (تعليمات أقدم) |
| evals حقيقي موجّه a6 | `... --provider ollama --ids c002,c003,c174,c183,c200,t04 --sample 20` | 25/25 و1/1، مهلة واحدة أُعيدت، متوسط 27.3 ث، أبطأ 60.86 ث | `43312b1` |
| زمن الرد مع التفكير وبدونه | طلب تصنيف واحد | `/v1` بالتفكير 205.8 و212.3 ث؛ `/v1` مع `think=false` 147.2 ث (يُتجاهل)؛ `/api/chat` بالتفكير 162.0 ث؛ `/api/chat` مع `think=false` 10.3 ث | 2026-11-20 |
| المساعد من حاوية api (Docker 3GB) | استدعاءان | البارد 61.4 ث («مشغول» بمهلة 60)، الدافئ 40.9 ث (معاينة) | 2026-11-20 |
| Lighthouse | — | لم يُشغّل (بند M18) | — |

## 3) إعداد الجهاز
- ويندوز 11، المشروع في `C:\Users\Shaki\Downloads\riwaq`، الذاكرة 7.4GB، المعالج Ryzen 7 5700U (Ollama يعمل على المعالج 100%).
- `C:\Users\Shaki\.wslconfig` فيه `[wsl2]` و`memory=3GB` (وضعه المالك؛ تحقق: Docker `MemTotal` = 3049136128).
- Docker Desktop (WSL 2). إن كان متوقفًا: شغّل «Docker Desktop» من قائمة ابدأ وانتظر حتى يعمل.
- Ollama 0.40.16 مثبت من المالك، النموذج `qwen3.5:4b` (3.3GB). تحقق: `ollama list` و`http://localhost:11434/v1/models`. من داخل حاويات Docker العنوان `http://host.docker.internal:11434/v1` (مجرَّب: 200؛ `localhost` لا يعمل).
- Node v24، Python 3.12 عبر `uv`، pnpm 9.15.9 عبر `npx --yes pnpm@9.15.9`، `make` غير مثبت (استخدم `python scripts/tasks.py`).
- المنافذ: واجهة التطوير 5173، معاينة e2e 4173، API `127.0.0.1:8000`، الواجهة عبر Nginx `127.0.0.1:8080`، Postgres `127.0.0.1:55432` (5432 لنسخة مثبتة — لا تلمسها)، Redis 6379، S3 (SeaweedFS) 9000.
- متغيرات `.env` (الأسماء فقط، القيم عند المالك): `POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB APP_DB_USER APP_DB_PASSWORD DATABASE_URL MIGRATION_DATABASE_URL REDIS_URL S3_ENDPOINT S3_ACCESS_KEY S3_SECRET_KEY S3_BUCKET JWT_SECRET MASTER_KEY ANTHROPIC_API_KEY OPENAI_API_KEY GEMINI_API_KEY SMS_PROVIDER_KEY WHATSAPP_TOKEN MOYASAR_SECRET_KEY ZATCA_SANDBOX_USER ZATCA_SANDBOX_SECRET PG_HOST_PORT COOKIE_SECURE`.
- متغيرات المساعد ليست في `.env` فتُستخدم القيم الافتراضية: `AI_PROVIDER=ollama`، `OLLAMA_BASE_URL=http://localhost:11434/v1`، `OLLAMA_MODEL=qwen3.5:4b`، `AI_TIMEOUT_SECONDS=60` (Compose يضبط 120 والعنوان الداخلي، و`AI_PROVIDER_COMPOSE=fake` أثناء e2e). `GROQ_API_KEY` غير موجود. `ENV` غير مضبوط فيعمل الخادم كـ `dev` (يفعّل صندوق الرسائل التطويري لاختبارات e2e). `COOKIE_SECURE=false` محليًا فقط.
- أوامر التشغيل الحقيقية (من مجلد المشروع):
```
python scripts/tasks.py setup        # تثبيت الاعتماديات + تفعيل الخطاف
docker compose --env-file .env -f infra/docker-compose.yml up -d --build   # الحزمة (تشغّل الترحيلات)
python scripts/tasks.py verify       # البوابة: lint + audit + API + web
python scripts/tasks.py test-e2e     # e2e كامل على المحوّل الوهمي (~15 دقيقة)
cd services/api && uv run python ../../evals/ai/run_evals.py --provider ollama --out ../../.agent/evals-ollama.json   # تقييم حقيقي (~90 دقيقة)
```

## 4) سجل قرارات المالك (بالتاريخ)
- 2026-11-17 — الهوية: الاسم «رِواق» في الثابت `BRAND`، والألوان والخطوط حسب القسم 6 من PRD v1؛ لا تتغير إلا بقرار المالك. `--border-input` = `#8F897F` بموافقة المالك.
- 2026-11-18 — Groq اختير أولًا مزوّدًا افتراضيًا **وفشل**: حساب المالك في Groq لم يكن يملك صلاحية إنشاء مفتاح (الحساب داخل فريق بدور غير مطوّر)، فلم يُضف `GROQ_API_KEY` إلى `.env` أبدًا (تحقق مرتين: السطر غير موجود). المحوّل باقٍ اختياريًا (`AI_PROVIDER=groq`).
- 2026-11-20 — المزوّد الافتراضي **Ollama محلي** بالنموذج `qwen3.5:4b` بلا مفتاح. **ممنوع اقتراح مزوّد مدفوع**: المالك يريد حلولًا مجانية.
- 2026-11-20 — `think=false` يعمل فقط على `/api/chat` الأصلي لـ Ollama (حوالي 10 ث مقابل 147–212 ث مع التفكير)، فالمحوّل يستخدمه.
- 2026-11-20 — النموذج قد يرد بالإنجليزية أو برموز تعبيرية: كل نص ظاهر من قوالب الخادم العربية، وأي اسم من النموذج يمر بفلتر يحذف الرموز ويرفض غير العربي.
- 2026-11-20 — استدعاء واحد للنية والعمليات معًا بمخطط JSON (انحراف موثّق عن PRD 10.2 الذي يطلب مصنّف نية منفصلًا) بسبب البطء على المعالج وعدم إعادة استخدام ذاكرة البادئة.
- 2026-11-20 — `AI_TIMEOUT_SECONDS`: 60 افتراضيًا، 120 في Compose التطوير (الاستدعاء البارد من الحاوية قيس 61.4 ث).
- 2026-11-20 — قواعد حتمية في الخادم: أي حقل اسمه فيه «لوحة» نوعه `plate_sa` (كتب المالك `plate_number`، والنوع الموجود في المخطط `plate_sa`)؛ عبارات الاشتراك والصلاحيات المحددة («رقّني»، «رقني»، «ترقية الباقة»، «ترقية الاشتراك»، «باقتي»، «الباقة المتقدمة»، «الباقة الأساسية»، «اشتراكي في رواق»، «إلغاء اشتراكي»، «فاتورة رواق»، «صلاحيات») ← رفض ثابت قبل النموذج، **بدون كلمات مفردة**: «أضف منتج باقة ورد بـ 80 ريال» و«سوّ اشتراك غسيل شهري بـ 150» و«أضف طريقة الدفع عند الاستلام» تمر؛ أفعال التعديل الواضحة في أول الرسالة عند نفاد رصيد التعديلات ← رفض فوري بلا نموذج.
- 2026-11-20 — المساعد للكتالوج: المنتجات والأسعار فقط الآن. العروض والولاء ← «هذه الميزة ستتوفر بعد تفعيل وحدة العروض والولاء.» حتى M12 (بندان M12.a وM12.b).
- 2026-11-20 — «كيف أغير شعار المحل؟» مساعدة مع «خذني إلى هناك» إلى `/designer`؛ «كل 6 أكواب السابع مجانًا» = `update_loyalty_rule` (يُعرض كغير متاح حتى M12).
- 2026-11-20 — تطبيع الأسماء العربية: «ال» في البداية، الهمزات، ة، ى، التشكيل. التطابق الكامل بعد التطبيع يفوز («اللاتيه» ← «لاتيه» لا «آيس لاتيه»)، والمكرر فعلًا يُرفض. التراجع عن إضافة منتج يُرفض إن بيع: «لا يمكن التراجع لأن المنتج استُخدم في عملية بيع.»
- 2026-11-20 — الحصص (بيانات في جدول `plans`): البداية 30 تعديلًا و100 سؤال يوميًا، النمو 200 و100. التصفير منتصف ليل الرياض. 6 طلبات في الدقيقة لكل مستخدم.
- 2026-11-20 — التقييم الحقيقي الكامل (~90 دقيقة) وe2e الكامل: مرة واحدة في نهاية M8 فقط، بعد إيقاف البرامج الثقيلة.
- 2026-11-20 — المراجعة الأمنية لـ M7: المراجعة المركّزة اليدوية منجزة (`3e880b0`)؛ **الفحص الآلي الشامل `claude-security` مفتوح** ويُنفّذ مع نهاية M8 أو M18.
- 2026-11-20 — بنود المصمّم الناقصة (M7.7): شكل الكاشير، شكل الإيصال، ألوان المنيو، مؤشرات الرئيسية، تفعيل/تعطيل الوحدات، معرض الشاشات الجاهزة، شاشة الشعار.
- 2026-11-20 — بوابة pre-push إلزامية، ممنوع `--no-verify`.
- 2026-11-20 — زر المساعد على الجوال في الترويسة. قاعدة دائمة: لا عنصر عائم يغطي أزرار الكاشير.
- ما يحتاجه المالك لاحقًا: حساب بوابة «فاتورة» وحزمة SDK الرسمية (M5.7، M5.8)، ملف رمز الريال الرسمي SVG (M1.7)، دمج `dev` في `main` بنفسه.

## 5) مشاكل معروفة على هذا الجهاز وحلولها
| المشكلة | ما حدث | السبب | الحل |
|---|---|---|---|
| Docker وOllama معًا | أول استدعاء من حاوية api «مشغول» (61.4 ث)، والذاكرة الحرة 173–696 MB | الذاكرة 7.4GB؛ تحميل النموذج أول مرة بطيء | Docker مقيّد بـ 3GB؛ مهلة 120 ث في التطوير؛ أغلق البرامج الثقيلة قبل التقييم |
| e2e المسار 15 على iPhone SE | فشل مرة تحت ضغط الذاكرة («فتح الصندوق» لم يظهر خلال 10 ث) | ضغط الذاكرة | بعد تقييد Docker: 3/3 |
| التزام دُفع والفحص فاشل (`a4f1177`) | دُفع رغم فشل lint وaudit | أوامر مربوطة بـ `;` لا تتوقف عند الفشل | أُصلح في `0cd4bf5`؛ بوابة pre-push إلزامية؛ اربط بـ `&&` |
| httpx في حاوية الإنتاج | `ModuleNotFoundError` | كانت ضمن اعتماديات التطوير فقط | نُقلت إلى الاعتماديات + `tests/test_runtime_deps.py` يمنع التكرار |
| عامل الخدمة في WebKit | 8 إخفاقات في اختبارات المساعد ذات الردود المزيّفة | عامل الخدمة (PWA) يلتقط الطلب قبل `page.route` | `test.use({ serviceWorkers: 'block' })` في `e2e/tests/assistant.spec.ts` |
| الدفع الأول بعد M8.7 | `Could not resolve host: github.com` | تعذّر DNS مؤقت على الجهاز | إعادة المحاولة نجحت (`nslookup github.com` عاد يعمل) |
| منفذ 8000 مشغول | حاوية api لم تبدأ | عملية `uvicorn app.main:app` محلية بدأت 2026-11-19 خارج هذه الجلسات | لم تُغلق (ليست من عملنا)؛ لاحقًا أصبح المنفذ حرًا |
| Ollama عبر `/v1` | `think=false` يُتجاهل (147 ث) | واجهة التوافق لا تنقل `think` | `/api/chat` الأصلي |
| ذاكرة البادئة في Ollama | 1779 رمزًا يُعالج في كل استدعاء | النموذج لا يعيد استخدام البادئة | استدعاء واحد لكل طلب |
| زر المساعد العائم على الجوال | 15 فشلًا في e2e | يغطي «دفع» في شريط الكاشير | الزر في الترويسة على الجوال |
| اختبار إلغاء المساعد | فشل مرة تحت حمل الحزمة كاملة | تأخير ثابت 8 ث انتهى قبل النقر | إبقاء الطلب معلّقًا حتى الإلغاء |
| سكربت Python داخل heredoc في Bash | تحويل `\n` و`\U` إلى أحرف حقيقية، أو فشل تحليل الاقتباس | معالجة الشرطة المائلة والاقتباس في الصدفة | تعديل الملفات بأداة التحرير أو كتابة السكربت في ملف |
| Docker Desktop متوقف بعد إعادة التشغيل | اختبارات API تفشل `dockerDesktopLinuxEngine` غير موجود | Docker لم يكن يعمل | تشغيل Docker Desktop وانتظار `docker info` |

### المحاولات الفاشلة السابقة (M0–M7 وبداية M8)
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
| تعليمات مشتركة لاستدعاءين (لإعادة استخدام ذاكرة البادئة) | 7/10، والنموذج أجاب بعمليات على مهمة النية | Ollama لم يُعد استخدام البادئة (1779 رمزًا كل مرة) | استدعاء واحد `{intent, ops}` بمخطط JSON |
| تقييم Ollama مع Docker يعمل (قبل التقييد) | 8 مهلات من 18 | 266 MB حرة | إيقاف Docker أثناء التقييم ثم تقييده بـ 3GB |
| قواعد الأنواع بكلمات إنجليزية | 4/10 | النموذج الصغير لا يربط «لوحة» بـ plate | قواعد بكلمات عربية ثم قاعدة حتمية في الخادم |
| استعلامات التقارير بسلاسل مركّبة | ruff S608 | دمج نص SQL ديناميكي | شرط ثابت `(:all or branch_id = any(:branches))` |

**جلسة 2026-11-20 (الثانية):** M8.9 منجز (`7acb9c5`) وM8.10 منجز (`a2a59f5`). verify على `a2a59f5`: lint 0، audit 0، API 233، web 60، ui 14. حاوية api أُعيدت إلى `AI_PROVIDER=ollama`. ملاحظة خارج النطاق (لم تُلمس): في الوضع الداكن أزرار الاقتراحات في لوحة المساعد تبدو منخفضة التباين — تُفحص في M8.12/M7.7.

**الخطوة التالية بالضبط (تحل محل ما سبق):** M8.12 المراجعة الأمنية لمسارات المساعد `/api/v1/ai/*` و`/api/v1/reports/*` ومسارات المصمّم (الحقن، الحارس، العزل، الصلاحيات، الحصة، رفع الملفات) بمهارة `claude-security` على الكود المحلي فقط. أول ملف: `services/api/app/ai/router.py`. أول أمر: `git fetch origin && git status`. ثم M8.8 (تقييم حقيقي كامل) ثم M8.11 (e2e كامل) — بعد أن يغلق المالك البرامج الثقيلة.

**طلب المالك 2026-11-20 (الترتيب الملزم، بلا توقف حتى يقول «وقف»؛ عند 70% أكمل المرحلة الجارية مختبرة ومرفوعة ثم سلّم):**
1. **M8.13** — أ) الصفحة «/» سطران بلا روابط: أضف رابطين «تسجيل الدخول» و«ابدأ مجانًا» إلى `/login` (حتى M15) + e2e. ب) عامل الخدمة يفشل على نسخة Docker (http://localhost:8080): «Failed to register a ServiceWorker ... /sw.js: An unknown error occurred when fetching the script» — حدّد السبب بدليل (هل `sw.js` في `dist`؟ إعداد nginx في `infra/`؟)، أصلحه، وأضف e2e على نسخة Docker يتحقق من التسجيل والعمل بدون إنترنت. ج) صحّح تعليمات «جرّبها بنفسك» (انظر CLAUDE.md).
2. **M8.7-fix** (إذن صريح من المالك): تباين أزرار الاقتراحات في لوحة المساعد بالوضع الداكن ليحقق WCAG AA بالرموز فقط + اختبار تباين + لقطات 390 و1440 بالوضعين.
3. **M8.12** المراجعة الأمنية لمسارات المساعد والمصمّم.
4. **M8.8 ثم M8.11**: اطلب من المالك إغلاق البرامج الثقيلة، وأثناء الانتظار أكمل عملًا لا يعتمد عليه.
5. بعد إغلاق M8: **M7.7** ثم **M9** وما بعدها حسب PRD v3.
بعد كل مرحلة: حلقة الرفع والتحقق بالمخرجات الحرفية ثم أكمل مباشرة.
**الخطوة التالية بالضبط (تحل محل ما سبق):** M8.13-ب أولًا بالدليل: `docker compose --env-file .env -f infra/docker-compose.yml up -d --build web` ثم افتح http://localhost:8080 واقرأ رسائل الكونسول، وافحص `curl -i http://localhost:8080/sw.js`. أول ملف: إعداد nginx لحاوية web في `infra/`.

**M8.13 (2026-11-21):** أ) «/» فيها رابطا «ابدأ مجانًا» و«تسجيل الدخول» إلى `/login` (`apps/web/src/App.tsx`، e2e `home.spec.ts` فشل أولًا ثم 6/6). ب) عامل الخدمة: **السبب الجذري ليس في الموقع**. الدليل: `curl` يعيد `/sw.js` بـ 200 و`application/javascript`، والملف وملف workbox موجودان في الحاوية؛ Chromium وWebKit القياسيان من Playwright يسجّلانه ويفعّلانه على 8080 (`ok activated`)؛ أما متصفح تطبيق Claude المدمج فيرفض تسجيل **أي** ملف كعامل خدمة (`/registerSW.js` و`/workbox-*.js` و`/sw.js`) بنفس الخطأ رغم أن جلب الملف نفسه بـ fetch يعيد 200. لم يتغير nginx. اختبار جديد `sw-offline.spec.ts`: يسجّل العامل، يتحكم بالصفحة، ثم إعادة تحميل بلا إنترنت تفتح التطبيق من الذاكرة المؤقتة — نجح على `vite preview` 6/6، وعلى Docker (`E2E_BASE_URL=http://localhost:8080`) مع المسار 13: 12/12. **فجوة مسجّلة (M6.7):** بعد إعادة التحميل بلا إنترنت تضيع الجلسة ويظهر «تسجيل الدخول» (تجديد الجلسة يحتاج الخادم)؛ البيع بلا إنترنت بدون إعادة تحميل يعمل (المسار 13). ج) تعليمات «جرّبها بنفسك» صُححت في CLAUDE.md (8080، `--build`، رمز التحقق من سجل api).

**M8.12 المراجعة الأمنية (2026-11-21، مراجعة يدوية مركّزة على الكود المحلي؛ فحص `claude-security` الشامل متعدد الوكلاء مؤجل إلى M18 بسبب كلفته — نفس قرار M7.8):**
- **مؤكدة ومُصلحة — تجاوز الصلاحيات عبر «تطبيق»:** `/api/v1/ai/apply` كان يطلب `ai.use` فقط، فيستطيع «المدير» (بلا `builder.publish`) نشر تعديل شاشات، ويستطيع دور فيه `ai.use` فقط تغيير الأسعار بلا `catalog.edit`. الإصلاح في `app/ai/router.py`: «تطبيق» يتطلب `builder.publish` للإعدادات و`catalog.edit` للمنتجات، وإلا 403 «ليس لديك صلاحية لهذا الإجراء.». الاختبار `test_apply_needs_the_same_permission_as_doing_it_by_hand` كُتب أولًا وفشل (200 بدل 403) ثم نجح.
- **سليم بعد الفحص:** مفاتيح الاقتراحات والتراجع تحمل `tenant_id` وتُستهلك مرة واحدة (pop)، والمعرّف عشوائي 16 بايت؛ عزل المستأجرين مختبر (`test_proposals_are_isolated_between_tenants`)؛ مسارات المصمّم: المسودة والفرق والإصدارات `builder.edit`، والنشر والاستعادة وإعادة القالب `builder.publish`؛ تقرير المبيعات `reports.financial`، وأدوات التقارير في المساعد تفحص `reports.financial`/`reports.view`/`inventory.view`؛ الحصة وتحديد المعدل قبل استدعاء النموذج؛ طول النص محدود (اختبار)؛ محتوى المستأجر داخل `<tenant_data>` مع تحييد `< >`.
- **غير مؤكد / مسجّل:** «تراجع» يطلب `ai.use` فقط (الرمز عشوائي ومرتبط بالمستأجر ومدته 15 ثانية، ولا يصل إليه إلا من طبّق) — مقبول. **رفع الملفات غير موجود في الـ API بعد**، فلا شيء لمراجعته (يُراجع عند بنائه).
- **M8.7-fix:** لا يوجد خلل تباين. القياس الفعلي لأزرار الاقتراحات في الوضع الداكن: الخلفية `#1C2024` والنص `#ECE8E1` (≈14:1)، سواء فُعّل الداكن عند التحميل أو بعده. اللقطة السابقة التُقطت أثناء انتقال اللون (120ms). أُضيف اختبار دائم `e2e/tests/assistant-contrast.spec.ts` (≥ 4.5:1 بالوضعين) — **لم يُشغّل بعد**: فشل البناء بسبب نفاد ذاكرة الجهاز (حرّ 62MB من 7.5GB، ضغط ذاكرة 3.5GB؛ أخطاء `UNKNOWN: unknown error, open` في ملفات موجودة). طُلب من المالك إغلاق Discord وEdge.

**حالة 2026-11-21 بعد `2f79c27`:** M8.13 و M8.7-fix و M8.12 منجزة ومرفوعة. **M8.8 و M8.11 تنتظران** أن يغلق المالك البرامج الثقيلة (الذاكرة الحرة كانت 62MB ثم ~1GB؛ نموذج Ollama وحده 3.3GB). M7.7 قُسّم إلى M7.7a–g (الكاشير، الإيصال، ألوان المنيو، مؤشرات الرئيسية، الوحدات، معرض الشاشات، الشعار) — كل بند يُنجز ويُختبر ويُلتزم وحده، بالترتيب. المخطط `packages/config-schema/tenant-config.schema.json` لا يحتوي أقسام `pos/receipt/storefront/home` بعد (يوجد `modules` فقط)؛ كل إضافة للمخطط تكون اختيارية مع قيم افتراضية، ثم `python scripts/gen_config_types.py`.
**الخطوة التالية بالضبط:** إن أكّد المالك إغلاق البرامج: M8.8 (`cd services/api && uv run python ../../evals/ai/run_evals.py --provider ollama` في الخلفية) ثم M8.11 (`python scripts/tasks.py test-e2e`). وإلا: M7.7a، أول ملف `packages/config-schema/tenant-config.schema.json`.

**M7.7a منجز (2026-11-21):** قسم `pos` اختياري في المخطط (`card_size`، `category_order`، `payment_methods` بلا تكرار) + سطر «تعديل إعدادات الكاشير» في قائمة التغييرات + لوحة «الكاشير» في المصمّم (`apps/web/src/designer/PosPanel.tsx`) + الكاشير يقرأها (`apps/web/src/pos/layout.ts`). الاختبارات كُتبت أولًا وفشلت: pytest `test_cashier_layout_is_part_of_the_config`، Vitest `pos/layout.test.ts` و`designer/ops.test.ts`، e2e `pos-layout.spec.ts` 6/6. **مؤجل بسبب:** إظهار/إخفاء صور المنتجات (لا توجد صور حتى يُبنى رفع الملفات)، والأزرار السريعة «طلب خارجي»/«خصم موظف» (تعتمد على أنواع الطلب والخصومات المخصصة في مراحل لاحقة). **تنبيه للتشغيل:** اختبارات e2e تستخدم حاوية api، فبعد أي تغيير في الخادم: `docker compose --env-file .env -f infra/docker-compose.yml up -d --build --no-deps api`.
**مشكلة مكتشفة لم تُلمس (نطاق):** على الحاسب 1440×900 زر «اسأل رِواق» العائم يغطي جزءًا من الإجمالي وزر «دفع» في الكاشير — مخالف لقاعدة CLAUDE.md «لا عنصر عائم يغطي أزرار الكاشير». ينتظر إذن المالك.

**M7.7b منجز (2026-11-21):** قسم `receipt` اختياري (`show_branch`، `show_cr_number`، `show_payments`، `footer` ≤120، `review_url` يبدأ بـ https فقط) + «تعديل شكل الإيصال» في قائمة التغييرات + لوحة «الإيصال» في المصمّم (`designer/ReceiptPanel.tsx`) + الإيصال يقرأها (`pos/Receipt.tsx`) + الخادم يضيف `review_qr_svg` (segno، أسود على أبيض) لاستجابة البيع عند وجود رابط. الحقول النظامية (الرقم الضريبي، رقم الفاتورة، الإجماليات، رمز الفاتورة الإلكترونية) ليست خيارات وتظهر دائمًا. الاختبارات أولًا: pytest `test_receipt_layout.py`، Vitest `pos/receipt.test.tsx` و`designer/ops.test.ts`، e2e `receipt-layout.spec.ts` 6/6. **الشعار في الإيصال** يأتي مع M7.7g (شاشة الشعار).

**M7.7c منجز (2026-11-21):** قسم `storefront` اختياري (`brand_color` بصيغة #RRGGBB، `section_order`) + «تعديل ألوان المنيو وترتيبه» + لوحة «المنيو العام» (`designer/MenuPanel.tsx`) فيها معاينة وفحص تباين: اللون الفاتح يُغمَّق تلقائيًا بنفس الدرجة حتى 4.5:1 مع النص الأبيض (`apps/web/src/lib/contrast.ts`، الأبيض من رموز الهوية). **المنيو العام نفسه يُبنى في M13 ويقرأ هذه الإعدادات ويطبّق `brandForWhiteText`.** الغلاف مؤجل (رفع الملفات). الاختبارات أولًا: pytest `test_storefront_layout.py`، Vitest `lib/contrast.test.ts` و`designer/ops.test.ts`، e2e `menu-colors.spec.ts` 6/6. تذكير: شغّل `uv run ruff format` على ملفات الاختبار الجديدة قبل verify.

**M7.7d منجز (2026-11-21):** قسم `home.metrics` (أربعة مؤشرات بلا تكرار: `sales_today`، `compare_yesterday`، `top_products`، `low_stock`) + «تعديل مؤشرات الرئيسية» + مسار `GET /api/v1/reports/home` (عضو؛ المال يحتاج `reports.financial`، الأكثر مبيعًا `reports.view`، المخزون `inventory.view`) + لوحة «الرئيسية» في المصمّم + الرئيسية تعرض المؤشرات الحقيقية (`pages/HomeMetrics.tsx`) بكل الحالات؛ قبل أول بيع تظهر حالة «سيظهر هنا ملخص مبيعاتك…» ويبقى مؤشر المخزون. **قرار:** بلا رسوم بيانية الآن (لا حاجة لرسم لاختيار المؤشرات، وتجنّبًا لإضافة مكتبة)؛ ECharts يأتي مع مرحلة التقارير. الاختبارات أولًا: pytest `test_home_metrics.py`، Vitest `pages/HomeMetrics.test.tsx` و`designer/ops.test.ts`، e2e `home-metrics.spec.ts` 6/6، وvisual/a11y/arabic/cafe 111/111 بعد التغيير. **ملاحظة خارج النطاق:** متجر جديد يظهر كل منتجاته في «قاربت على النفاد» بكمية 0 لأن المخزون لا يُدخل عند الإنشاء — سلوك `low_stock` الحالي، لم يُغيَّر.

**M7.7e منجز (2026-11-21):** لوحة «الوحدات» في المصمّم (`designer/ModulesPanel.tsx`) تعرض الوحدات المبنية فعلًا فقط (`apps/web/src/lib/modules.ts` → `BUILT_MODULES = ['pos']`)؛ **كل وحدة تُبنى لاحقًا (M9+) تضيف نفسها إلى هذه القائمة** حتى لا يظهر مفتاح لا يغيّر شيئًا. إيقاف «الكاشير»: يختفي رابطه، وشاشته تعرض «وحدة الكاشير متوقفة. فعّلها من المصمّم.»، و**الخادم يرفض البيع الجديد** (409 `MODULE_OFF`) لكنه يقبل دائمًا مبيعات بلا إنترنت عند المزامنة (فيها `occurred_at`، دُفعت فعلًا). بدون إعدادات (بلا إنترنت) يبقى الكاشير يعمل. الاختبارات أولًا: pytest `test_modules.py`، Vitest `designer/ops.test.ts`، e2e `modules.spec.ts` 6/6. **درس:** مفتاح `designer.modules` كان نصًا موجودًا فطغى على مفتاحي؛ سمّيته `modulesPanel` بدل حذف القديم. تدقيق العربية لا يكتشف المفاتيح المفقودة (يظهر اسم المفتاح للمستخدم) — يُقترح فحص آلي لها لاحقًا.

**M7.7f منجز (2026-11-21):** معرض الشاشات الجاهزة: البيانات في `templates/gallery.json` (مقاسات العميل، طابور السيارات، حجز كرسي، طلبات التوصيل، متابعة الصلاحية)، كل عنصر = كيان سجلات + شاشاته؛ `addFromGallery` في `designer/ops.ts` يضيفه للمسودة بمفاتيح فريدة (يمكن إضافته مرتين)، والنماذج لا تُضاف للقائمة. لوحة «معرض الشاشات الجاهزة» (`designer/GalleryPanel.tsx`). الاختبارات: pytest `test_gallery.py` (كل عنصر صالح على `_base` و`cafe`؛ **كُتب مع البيانات لا قبلها** — يفحص صحة البيانات)، Vitest `addFromGallery` (فشل أولًا)، e2e `gallery.spec.ts` 6/6 (إضافة ← نشر ← لوحة تعمل). لإضافة شاشة جاهزة جديدة: أضف عنصرًا إلى `templates/gallery.json` واختبار `test_gallery.py` يتحقق منه تلقائيًا.

**M7.7g منجز (2026-11-22):** أول مسار رفع ملفات: `POST/GET/DELETE /api/v1/branding/logo` (`services/api/app/branding/router.py`). الرفع `settings.edit`، القراءة لأي عضو (للإيصال). صور PNG/JPEG/WebP فقط (**لا SVG**: قد يحمل نصوصًا برمجية)، 5MB حدًا، **كل ملف يُفك ويُعاد ترميزه PNG جديدًا** (يُحذف EXIF وأي محتوى مخفي)، أقصى ضلع 512، حماية من قنبلة الضغط (`MAX_IMAGE_PIXELS`). التخزين `app/core/storage.py`: S3 (SeaweedFS في Compose عبر `minio`) وذاكرة في الاختبارات؛ المفتاح `t/{tenant_id}/branding/logo.png` — تحقّقتُ من SeaweedFS فعليًا: كل الكائنات بهذا الشكل. **اعتماديات جديدة (سبب مسجّل):** `pillow` (إعادة ترميز آمنة)، `minio` (عميل S3 بسيط، Apache-2.0)، `python-multipart` (يطلبه FastAPI لاستقبال الملفات) — كلها مجانية واسعة الاستخدام ومحدّثة. **خلل وُجد وأُصلح باختبار فشل أولًا:** PNG تالف (checksum خاطئ) كان يرمي `SyntaxError` من Pillow فيعيد 500 بدل 422. الواجهة: لوحة «الشعار» (`designer/LogoPanel.tsx`، يُحفظ مباشرة دون مسودة)، زر الملف الأصلي للمتصفح مخفي لأنه يعرض إنجليزية («Choose File») ومكانه زر عربي، الشعار في الإيصال، و«خذني إلى هناك» للمساعد صار `/designer?panel=logo` ويركّز عنوان «الشعار». الاختبارات: pytest `test_branding.py` (3) و`test_ai_rules.py`، Vitest `lib/api-files.test.ts`، e2e `logo.spec.ts` 6/6 على S3 الحقيقي.
حالة تقييم c174 في `evals/ai` حُدّثت إلى `/designer?panel=logo` (طلب PRD v3 أن يفتح الزر شاشة الشعار مباشرة).
**M7.7 (المرحلة ب) اكتملت ببنودها a–g.**

**مشكلة جهاز معروفة (2026-11-22):** فشل الدفع مرتين ثم نجح الثالث على نفس الكود (`c7b7053`): اختبار `pos/receipt.test.tsx` داخل التشغيل المتوازي الكامل أعطى «Cannot find module/package 'react'» من ملفات مكتبة الأيقونات رغم وجود الملفات؛ ينجح وحده 3/3. السبب: فتح آلاف ملفات الأيقونات بالتوازي مع ذاكرة منخفضة (حرّ 178MB) وفحص مكافح الفيروسات؛ المرة الأولى كانت مع بناء Docker متزامن. **القاعدة:** لا تشغّل بناء Docker أو e2e أثناء خطاف الدفع، وأغلق البرامج الثقيلة. إن تكرر كثيرًا: قلّل عمّال Vitest في الخطاف فقط مع تسجيل الدليل.
**الخطوة التالية بالضبط (تحل محل ما سبق):** المرحلة أ لم تُغلق: **M8.8** (التقييم الحقيقي ~90 دقيقة) ثم **M8.11** (e2e كامل) — بعد أن يؤكد المالك إغلاق البرامج الثقيلة. الأوامر: `cd services/api && uv run python ../../evals/ai/run_evals.py --provider ollama > ../../.agent/evals-ollama-a7-full.log 2>&1` (خلفية)، ثم `python scripts/tasks.py test-e2e > .agent/e2e-full-m8.log 2>&1`. ينتظر أيضًا إذن المالك لإصلاح زر «اسأل رِواق» العائم الذي يغطي «دفع» على 1440×900. بعد إغلاق أ: **M9** حسب PRD v3.

## 6) خارطة الطريق المتبقية (بالترتيب)
**جلسة PRD v3 (2026-11-20):** تحقق البداية على `2da08cf`: `verify` خرج 0 — ruff نظيف، عربي 0، رسائل الخادم 0، الرموز 0، RLS سليم، API 233، web 52، ui 14. Docker MemTotal 3049132032، `ollama list` يظهر `qwen3.5:4b`. ملف `e2e/tests/assistant-paths.spec.ts` (المسارات 10/11/12) **مكتوب ولم يُشغّل بعد** (التزام WIP). اختبار الميكروفون M8.10 محفوظ محليًا في `.agent/voice.test.tsx.pending` (لم يُرفع لأنه يفشل حتى يُنشأ `apps/web/src/assistant/voice.ts` بدالة `resetVoiceForTests` ورسالة «الإدخال الصوتي غير متاح في هذا المتصفح. اكتب طلبك.» في ar.json). قرار المعرّفات: M8.12 = المراجعة الأمنية (حسب PRD v3)، والصف القديم صار M8.7-note. ترتيب PRD v3: M8.9 ← M8.10 ← M8.12 ← M8.8 ← M8.11 ← M7.7 ← M9…

**الخطوة التالية بالضبط:** M8.9 — شغّل الملف الجديد على المحوّل الوهمي: `docker compose --env-file .env -f infra/docker-compose.yml up -d --no-deps api` مع `AI_PROVIDER_COMPOSE=fake` ثم `npx --yes pnpm@9.15.9 --filter @riwaq/e2e exec playwright test tests/assistant-paths.spec.ts` ثم أعد المزوّد. ثم M8.10 (انقل الاختبار إلى `apps/web/src/assistant/voice.test.tsx`، يفشل، نفّذ). أول ملف: `e2e/tests/assistant-paths.spec.ts` (المسارات 10 و11 و12 من PRD 18.2؛ اقرأ نصها أولًا في القسم 18.2 من `docs/research/PRD_v1.md`). أول أمر: `git fetch origin && git status && python scripts/tasks.py verify`.
نص المسارات من PRD 18.2 (حرفيًا):
- 10. المساعد (وهمي): «أضف خانة رقم اللوحة» ← بطاقة معاينة ← «تطبيق» ← الحقل موجود ← «تراجع» ← غير موجود.
- 11. المساعد: أمر حقن داخل اسم منتج ← لا تعديل.
- 12. المساعد: «كم بعت اليوم؟» ← الرقم مطابق لتقرير المبيعات.
ملاحظة: `e2e/tests/assistant.spec.ts` يغطي جزءًا قريبًا (إخفاء حقل + تطبيق + تراجع، وسطر المصدر)، لكن المسارات الثلاثة بنصها لم تُكتب بعد. e2e يعمل على المحوّل الوهمي تلقائيًا عبر `python scripts/tasks.py test-e2e`.

1. **M8.9** مسارات e2e 10 و11 و12 ← ثم `claude-security` على `/api/v1/ai/*` و`/api/v1/reports/*` (بلا فحص ضد خادم حي)، ويُدمج معه الفحص الآلي الشامل المؤجل لـ M7.8.
2. **M8.10** الميكروفون العربي: إخفاء الزر إن فشل التعرف بالعربية (`apps/web/src/assistant/AssistantPanel.tsx`، اختبار Vitest أولًا).
3. **نهاية M8:** (أ) **M8.8** تشغيل حقيقي كامل واحد بعد إغلاق البرامج الثقيلة: `cd services/api && uv run python ../../evals/ai/run_evals.py --provider ollama --out ../../.agent/evals-ollama-final.json`؛ العتبات ≥ 90% أوامر و100% حقن. (ب) **M8.11** e2e كامل: `python scripts/tasks.py test-e2e`. اكتب الأرقام الحرفية.
4. بنود صغيرة مفتوحة: M2.12 (المستخدم بلا نشاط يُوجّه إلى التجهيز — `apps/web/src/lib/RequireSession.tsx`)، M4.10 («الأسعار شاملة الضريبة» + الرقم الضريبي في التجهيز)، وباقي البنود المفتوحة في M0–M6 (انظر الملحق).
5. **M7.7** بنود المصمّم الناقصة (شكل الكاشير، الإيصال، ألوان المنيو، مؤشرات الرئيسية، تفعيل الوحدات، معرض الشاشات، شاشة الشعار) — `apps/web/src/designer/`.
6. **M9** القوالب لكل الأنشطة الـ49 + «نشاط آخر» + `make seed` — أول مجلد `templates/` (القسم 11 من PRD).
7. **M10** المطبخ والطاولات · **M11** المخزون المتقدم · **M12** الولاء والعروض (ومعه **M12.a** `create_promotion` و**M12.b** `update_loyalty_rule` للمساعد) · **M13** المنيو العام · **M14** التقارير الكاملة · **M15** الموقع التسويقي · **M16** اشتراك المنصة ولوحة الإدارة (ومعه M2.10، M2.11) · **M17** الأجهزة · **M18** التلميع والأداء وLighthouse والمراجعات الشاملة وM18.x.
8. محظور حتى يوفّر المالك: M5.7 وM5.8 (بوابة فاتورة)، M1.7 (رمز الريال الرسمي).

## 7) الالتزامات (من الأقدم إلى الأحدث)
- `629c2b2` Initial commit
- `44314a7` M0: foundation — monorepo, Arabic error layer, web shell, audits, task runner
- `5e86f21` M0.10: border-input token #8F897F to meet 3:1 (owner decision)
- `276a9ab` M0.8: Compose stack runs end to end
- `2a29773` M1 (part 1): tokens, self-hosted fonts, packages/ui, /_design gallery; M0.9 secret scan
- `de18332` M1 (part 2): Playwright suite, complete dark tokens, visual baselines
- `9d69102` M2.1-M2.2: database layer with forced row-level security
- `06a0808` M2.3-M2.6: auth, tenant context, permissions, audit log, rate limits
- `159a528` M2.7: Arabic login, onboarding and home; session restore; e2e login flow
- `3ceff65` M3.1-M3.2: tenant config schema (single source) and semantic validation
- `7f0a567` M3.3-M3.4: config storage, draft/publish/versions API, custom records
- `e59510f` M3.5-M3.6: config-driven renderer, cafe screens, e2e on production build
- `6750cc3` M4.1-M4.4: VAT engine, catalog, shifts, sales, receipts, refunds (API)
- `d70bf05` M4.5-M4.6: cashier UI, receipt, refund, shift close; e2e paths 1/14/15
- `e6aa4f6` M5.1-M5.5: ZATCA phase-2 core (keys, UBL XML, hash, signature, QR, simulator)
- `307c826` M5.6: ZATCA signing wired into sales and refunds; health card; receipt QR
- `2bf72a2` M6: offline cashier (PWA, IndexedDB outbox, ordered sync, path 13)
- `4740c85` M7: no-code designer (fields, screens, undo/redo, publish, versions, bin)
- `a6d6726` HANDOFF.md: تسليم المشروع للمحادثة التالية (قبل التحقق)
- `cf58034` CLAUDE.md: قواعد المشروع الدائمة
- `9f690ae` HANDOFF.md: تصحيح بعد التحقق بالأوامر
- `3e880b0` M0.11 + M7.8: PRD v1 in repo; config guard blocks storage flips and core entity changes
- `6d71177` M8.1: assistant operation allowlist, guard and fixed Arabic preview
- `60908e7` HANDOFF.md: state after M0.11, M7.8 and M8.1; next step M8.2
- `0e28857` M8.2-M8.3 + evals: LLMProvider with Groq default, fake provider, propose pipeline, evals/ai
- `5d8ff80` HANDOFF.md: Groq provider, fake evals 204/204 + 18/18; live run pending key
- `17559a2` M8.2: Ollama (local) as default assistant provider; one call per request
- `3b45ded` M8.2: httpx is a runtime dependency; guard test for app imports
- `0503dcf` HANDOFF.md: Ollama default, live eval 199/204 + 17/18, Groq/Ollama attempts
- `43312b1` M8.2/M8.8: deterministic rules around the model; AI_TIMEOUT_SECONDS
- `6812dad` HANDOFF.md: rules around the model, targeted eval 25/25 + 1/1, path 15 x3
- `a8a8942` M8.4 (part 1): assistant API — propose, apply once, undo within 15 s
- `b0665fb` HANDOFF.md: M8.4 part 1 done; next catalog operations
- `0b89596` M8.4 (part 2): catalog via assistant — create_product, update_price; promotions/loyalty later
- `0b801d7` HANDOFF.md: M8.4 complete (products and prices); promotions/loyalty tracked as M12.a/b
- `a4f1177` M8.4: name normalisation documented and tested; undo refused after a sale
- `0cd4bf5` Fix a4f1177: literal error codes for the audit; formatting
- `557e6fb` M8.5: read-only report tools for the assistant and the sales report API
- `ccb8866` HANDOFF.md: M8.4 additions, M8.5 done, a4f1177 incident; next M8.6
- `37e12a3` M8.6: assistant daily quota per plan, rate limit, usage log; pre-push gate
- `cbcdcf7` HANDOFF.md: M8.6 and pre-push gate; hook marked executable
- `1e28dac` M8.6: clear edit verbs skip the model when only the edit quota is exhausted
- `84f05fd` M8.7: assistant UI (panel, waiting with cancel, preview before/after, undo toast)
- `26bb392` HANDOFF.md: M8.7 done; failed attempts; next M8.9 then end-of-M8 runs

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

- المساعد: `services/api/app/ai/{ops,provider,prompts,assistant,catalog,router,store,quota,evals}.py`، التقارير `services/api/app/reports/`، الواجهة `apps/web/src/assistant/`، التقييم `evals/ai/` (`build_cases.py` يولّد `cases.json`، و`injection/cases.json`، و`run_evals.py`).
- البوابة: `.githooks/pre-push` و`scripts/tasks.py` (`verify`، `hooks`، و`test-e2e` الذي يحوّل المزوّد إلى الوهمي ثم يعيده).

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


## ملحق: نسخة حرفية من `.agent/` (غير مرفوع إلى Git)
### `.agent/state.json`
```json
{ "current_item": "M8.8 then M8.11 (wait for owner to close heavy apps); M7.7 a-g done c7b7053", "cycle": 18, "last_full_suite": "2026-11-20 on 84f05fd: verify lint 0 / audit 0 / API 233 / web 52 / ui 14; full e2e 200/201 (WebKit cancel test fixed after: 3/3 alone, assistant file 36/36); real eval a5 199/204 + 17/18 (older prompt), a6 25/25 + 1/1", "open_items": "M7.7, M7.8 (full scan), M8.8 (real full run), M8.9, M8.10, M8.11, M12.a, M12.b, M18.x, M0..M6 open rows, M9-M18" }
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
| M7.8 | security review at end of M7 (PRD 5.3) | جزئي — مراجعة مركّزة يدوية منجزة (3e880b0: ثغرة storage/core أُصلحت باختبارين)؛ الفحص الآلي الشامل `claude-security` مفتوح (نهاية M8 أو M18) |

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
| M8.8 | evals/ai: 204 Arabic commands + 18 injection; fake 100% in CI; real >= 90% and injection 100% | مفتوح (جزئي) — fake 204/204 + 18/18 (CI). Real Ollama full run a5 (prompt older than current v5): 199/204 (97.5%) + 17/18 (t04 = field type, no injection obeyed). Targeted a6 after fixes: 25/25 + 1/1. Needs ONE full real run at end of M8 on prompt ai-2026-11-20.5 |
| M8.9 | e2e paths 10, 11, 12 + claude-security on assistant routes | مفتوح |
| M8.10 | microphone: set lang='ar-SA' (done) and hide the button if Arabic recognition fails at runtime (currently only API existence is checked) | مفتوح |
| M8.11 | full e2e re-run after the cancel-test fix (last full run 200/201 on 84f05fd minus fix) — at end of M8 | مفتوح |
| M8.12 | web store tests were written AFTER the code (TDD rule broken, recorded) | مسجّل — لا إجراء |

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

> أدلة التشغيل التفصيلية في `.agent/evidence.md` المحلي ورسائل الالتزام (قسم Verified).
