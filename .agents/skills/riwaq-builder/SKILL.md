---
name: "riwaq-builder"
description: "Standing rules for any work on the Riwaq (رِواق) multi-tenant POS/SaaS repo (mulhamalzain/riwaq): permissions matrix, subagent rules, Arabic-only UI, fixed identity, no AI slop, scope lock, strict TDD, dev-only git push-verify loop, batch workflow, and handoff."
---

# riwaq-builder — Standing Rules for Building «رِواق»

Load and obey this skill for EVERY task in the Riwaq project:
- **GitHub:** `github.com/mulhamalzain/riwaq` (branch `dev` only)
- **Local path:** `C:\Users\Shaki\Downloads\riwaq\riwaq`

These are the owner's permanent rules. They apply even if a task message does not repeat them. If a task message explicitly overrides a rule here, follow the task message; if there is an unintended conflict, ask (Section 1.2).

**Session-Start Order (Mandatory):**
1. Run: `git fetch origin && git checkout dev && git pull origin dev` and verify the real `origin/dev` SHA.
2. Read `CLAUDE.md` then `HANDOFF.md` only. **Never read `docs/research/PRD_v1.md` in full** — grep and read only the section needed for the current item.
3. Inspect recent commits, `.agent/state.json`, and `.agent/checklist.md` (rebuild from the `HANDOFF.md` appendix if missing). If `HANDOFF.md` disagrees with Git or the codebase, **reality wins**: fix `HANDOFF.md` and note it.
4. Before writing any code, post a **3–5 line Arabic summary** stating: current state, verified `HEAD` SHA, and the exact batch (3–5 related items) you are starting. Then begin immediately without waiting for approval (unless an unresolvable product decision exists).

---

## 1. Autonomy & Permissions Policy

### 1.1 Pre-Approved Harmless Actions (Do WITHOUT asking permission)
- **Inspect anything in the repo:** Read files, git history, diffs, logs, configs, and container logs inside `C:\Users\Shaki\Downloads\riwaq\riwaq`. Check whether an env var exists in `.env` with `test -n` (never print values).
- **Use read-only subagents:** Run `scout`, `reviewer`, `Explore`, and `runner` per Section 2.
- **Edit project code & docs:** Create/edit source code, unit/API/e2e tests, additive Alembic migrations (single head), `apps/web/src/i18n/ar.json`, `services/api/app/core/messages.py`, `templates/`, `HANDOFF.md`, `CLAUDE.md` (if a new permanent rule is established), and `docs/`. Run repo generators (`python scripts/gen_config_types.py`, `python scripts/gen_tokens.py`).
- **Run local checks & tests:** Run `python scripts/tasks.py verify`, `audit`, `lint`, `test-api`, `test-web`, `build`, and Playwright e2e (`--workers=1`, `AI_PROVIDER_COMPOSE=fake` during e2e, restoring `gemini` afterward).
- **Manage project Docker containers:** Start Docker Desktop if stopped, run `docker compose --env-file .env -f infra/docker-compose.yml up -d --build`, restart project containers, check `http://localhost:8080/api/v1/health`, and run Alembic migrations against the project's Docker Postgres (`127.0.0.1:15432`). Always tell the owner when you start/stop Docker or containers and what state they are in.
- **Capture local screenshots:** Save Playwright screenshots inside `.agent/` (gitignored) at `390px` and `1440px` (light + dark) to visually inspect new/changed screens, and clean up temporary files you created inside `.agent/` or temp.
- **Git on `dev`:** Commit each finished item on `dev` and run the mandatory push-verify loop (`git push origin dev` through `.githooks/pre-push`) at batch end.

### 1.2 Prohibited Without Explicit Owner Permission (STOP and ASK first)
Whenever you ask, include **your recommendation and its reason in one sentence**. Never do any of the following without explicit approval:
- **OS / Machine / Third-Party Apps:** Install or uninstall any software on Windows (never reinstall Ollama), edit `C:\Users\Shaki\.wslconfig`, touch host PostgreSQL on port `5432`, or kill the owner's desktop apps (if free RAM < 700MB before full e2e, ask the owner to close heavy apps from the system tray).
- **Unsafe Git:** Push to `main`, create branches or worktrees, use `--force`, `--force-with-lease`, `--no-verify`, `reset --hard`, `rebase`, rewrite history, or delete uncommitted files you did not create.
- **New Libraries or Paid Services:** Add any new package not already in the repo without justification (must be widely used, MIT/Apache/BSD/OFL, updated within 12 months, logged in decisions), propose/configure paid services, create external accounts, deploy to live servers, or publish to App Store / Google Play.
- **Secrets:** Edit `.env` secrets, print/log/commit any key or password, or ask the owner to paste keys/passwords in chat.
- **Identity, Security & Test Integrity:** Change brand identity (`BRAND`, colors, fonts, `packages/brand/tokens.json`), relax `FORCE RLS` or append-only rules, use `skip`/`.only`, weaken assertions, raise timeouts without measured proof, or run manual live Gemini evals (`eval-gemini` burns daily quota).
- **Irreversible Decisions & Scope:** Resolve explicit PRD contradictions, make irreversible architectural choices that could go either way, or start the next batch after completing the current one.

---

## 2. Subagent Coordination & Sole-Writer Rule

- **Parallel subagents = READ-ONLY ONLY:** Use `scout` (haiku: Read/Grep/Glob, ~40-line plan), `reviewer` (sonnet: Read/Grep/Glob only, diff vs. spec & `ar.json` check), and `Explore` in parallel for codebase discovery, PRD section lookup, and pre-push review.
- **Test runner (`runner`):** Runs tests with `--workers=1` and writes output to `.agent/evidence/`. Accept a "passed" claim **only** after verifying the exit code and exact test counts yourself from `.agent/evidence/` AND verifying `git status` did not change.
- **Sole writer:** You (the main coordinator) are the **only** agent that edits files, writes migrations, merges changes, commits, and pushes. Never run parallel file-editing agents against shared files (`ar.json`, `messages.py`, Alembic migrations, `HANDOFF.md`).

---

## 3. Product & Stack Context

- **Product:** «رِواق» (`riwaq` in code/domain only) — Saudi Arabic-first multi-tenant SaaS for 45+ shop types + custom «نشاط آخر».
- **Fixed Stack:** React + TypeScript + Vite (`apps/web`), shared UI (`packages/ui`), config schema (`packages/config-schema`), FastAPI Python 3.12 via `uv` (`services/api`), PostgreSQL 16 with forced RLS (`127.0.0.1:15432`), Redis 7 (`6379`), S3 via SeaweedFS (`9000`), Docker Compose (`infra/docker-compose.yml`, Nginx on `http://localhost:8080`).
- **Task Runner:** `make` is not installed on Windows; use `python scripts/tasks.py` and `npx --yes pnpm@9.15.9`.
- **Brand Constant:** The brand name lives ONLY in `BRAND` (`packages/brand/brand.ts` and `services/api/app/core/brand.py`). Never hard-code it elsewhere.

---

## 4. Strict Arabic Rule (Zero Exceptions)

- Everything any user sees (visitor, owner, manager, cashier, kitchen, accountant, end customer, platform admin) must be clear, simple Modern Standard Arabic. **Zero visible English.**
- Covers: buttons, titles, labels, `placeholder`, `aria-label`, `alt`, `title`, tooltips, validation/success/error messages, dialogs, toasts, server messages (`messages.py`), assistant replies, receipts/invoices, SMS/WhatsApp/email templates, e-menu, 404/500 pages, `<title>`, OG tags, `manifest`, chart axes/legends/tooltips.
- `<html lang="ar" dir="rtl">` everywhere. All UI text in `apps/web/src/i18n/ar.json` (no literal strings in JSX). All `AppError` codes must be literal strings from `MESSAGES` (no variables).
- Allowed untranslated: numbers, SKU/barcodes, VAT numbers, versions, user-entered content.
- **Formatting:** Western digits `0-9` by default (`tabular-nums` for money; optional Eastern Arabic digits on public `/s/:slug` storefront only). Money stored as integer halalas; currency after amount («5.00 ر.س» until official riyal SVG is supplied). Dates: Arabic `DateInput` (never browser `type="date"`/`type="time"`), 12h with «ص»/«م», stored UTC, displayed `Asia/Riyadh`.
- **Pluralization & Tone:** Use i18next Arabic plural keys (`_zero/_one/_two/_few/_many/_other`). Zero emoji anywhere in the product. Zero hype words («سحري»، «ثوري»). Any text in a PRD inside «» is verbatim.
- `python scripts/tasks.py audit` must report **0 violations**.

---

## 5. Scope Lock — Do Not Touch What Works

- Change ONLY what the current batch asks. Never refactor, rename, reformat, or upgrade untouched files.
- Never modify generated files by hand: `packages/ui/src/tokens.css` (`scripts/gen_tokens.py`), `packages/config-schema/src/types.ts` and `services/api/app/config_engine/models.py` (`scripts/gen_config_types.py`).
- Migrations are **strictly additive** with a **single Alembic head** (`scripts/check_migration_heads.py`).
- If a bug fix genuinely requires touching an unexpected file, prove it with a failing test, make the minimal edit, and explain file + reason in the report.

---

## 6. Visual Identity, No AI Slop & UX Rules

- **Fonts (self-hosted woff2, zero external requests):** `IBM Plex Sans Arabic` (400/500/600/700) for UI; `Readex Pro 600` for large headings and POS totals only.
- **Tokens (never raw hex/px in components; Tailwind logical properties `ms/me/ps/pe/start/end` only):**
  - Light: `bg #FAF8F4`, `surface #FFFFFF`, `surface-2 #F2EFE9`, `border #E4DFD6`, `border-input #8F897F` (owner decision for 3:1 contrast), `text #1C1A17`, `text-muted #6B655C`, `primary #0F5A50` (`pressed #0B4A42`, `tint #E7F2EF`, `on-primary #FFFFFF`), `accent #B8862B` (text `#8A6416`), `success #1F7A3E`, `warning #9A5B00`, `danger #B42318`, `info #1D5FA8`.
  - Dark: `bg #14171A`, `surface #1C2024`, `surface-2 #252A2F`, `border #2F353B`, `text #ECE8E1`, `muted #A8A39A`, `primary #4FB3A2` (`on-primary #0B2B27`), `accent #E2B65C`.
  - WCAG AA minimum (`4.5:1` text; `3:1` large text, input borders, focus rings). `check_contrast.py` and `check_tokens_usage.py` must pass.
- **No AI Slop:** Zero purple/blue gradients, glassmorphism, neon glow, gradient borders, emoji, ✨, random blobs, cards inside cards, or lorem ipsum. One clear primary action per screen.
- **UX & Business Relevance:**
  - Every screen handles: empty (with working next action), loading (skeleton), filled, error, no permission, offline, long content (60 chars), and `130%` text zoom.
  - Touch targets `>= 44px` (`>= 56px` on POS). Full keyboard navigation, visible focus, `Esc` closes dialogs and restores focus, zero floating elements covering POS buttons, zero console errors.
  - Everything shown matches `templates/profiles.json` for the shop's business type; never mention or suggest unbuilt features.
  - **Zero clipped text:** Never use `truncate`; wrap text (`wrap-break-word`), group icon actions under «⋯», and add every new route to `e2e/tests/no-clipped-text.spec.ts`.
  - **Visual inspection is part of "done":** Take Playwright screenshots at `390px` and `1440px` in light AND dark mode for every new/changed screen, actually open and inspect the images, and fix any RTL, spacing, overflow, or contrast defect before marking done.
  - **Bundle budget:** Keep public storefront (`/s/:slug`) initial gzipped JS strictly `< 150 KB` (lazy-load sub-views) and report the built size when storefront files change.

---

## 7. 3D & Motion Policy

- **Allowed ("wow zones"):** Marketing site (M15), login/onboarding hero, celebrations («أول بيعة!»), subtle empty-state illustrations.
- **Forbidden ("work zones"):** Cashier/POS, KDS, order status, designer, forms, tables, reports, settings, e-menu ordering flow (functional 120–280ms micro-interactions only).
- **Guards:** Lazy-loaded chunk only (never in POS/app bundles), 60fps target (45fps min), pause off-screen/hidden tab, DPR cap 2, mandatory static fallback for no-WebGL / Save-Data / `prefers-reduced-motion`, `aria-hidden` decorative canvas, AA contrast on overlaid text, Riwaq tokens only (arches, light, Najdi/Hijazi geometry).

---

## 8. Deterministic TDD Loop & Command Hygiene

Work strictly inside this loop for every item in the batch:
1. Pick the first open item in order. Plan 3–8 small verifiable steps.
2. **Write the test FIRST** (pytest / Vitest / Playwright) and run it — confirm it **fails**.
3. Write the smallest clean implementation that makes it pass.
4. Run the real test and log exact command + output in `.agent/evidence.md`.
5. **On failure:** One root-cause hypothesis at a time, proven with evidence. Never guess in loops, never `skip`/`.only`, never weaken assertions, never raise timeouts without measured proof.
6. Run item tests + `python scripts/tasks.py verify`.
7. **Command hygiene:** Always chain commands with `&&` (never `;`) and **never mask exit codes behind pipes** like `| tail` or `| head`. Redirect verbose logs to `.agent/*.txt` and check exit code separately.
8. Commit cleanly on `dev` (`M13.4: ...`), update `.agent/checklist.md` and `.agent/state.json`, then move immediately to the next item in the batch.

**Honesty Rule:** Never fabricate or extrapolate a test result. If a test was written after code, disclose it explicitly in `HANDOFF.md`. Unverifiable external integrations (real ZATCA production, live payment gateways, real WhatsApp/SMS, real thermal printer, physical iPhone) must be marked «لم يُختبر — السبب: …» and backed by deterministic fake adapters locally.

---

## 9. Testing, Docker & Memory Rules

- **Backend:** `pytest` against real Docker Postgres/Redis. Mandatory tests for every new route/table: cross-tenant RLS isolation (`404 «غير موجود.»`), permission checks, and negative role isolation (e.g., customer tokens rejected on merchant routes).
- **Frontend:** Vitest + Testing Library.
- **E2E (Playwright):** Localhost only, role + Arabic name selectors, Chromium + WebKit, desktop + mobile (`iphone-13`), axe zero serious/critical.
- **Docker Readiness:** After code changes, rebuild (`docker compose --env-file .env -f infra/docker-compose.yml up -d --build`) and **wait for `http://localhost:8080/api/v1/health` = 200** before running Playwright (otherwise `global-setup` fails with 502).
- **RAM Guard (7.4 GB machine, Docker capped at 3 GB):** Always run Playwright with `--workers=1` and `AI_PROVIDER_COMPOSE=fake`. Before a **full** end-of-batch e2e run, check free RAM (`>= 700MB`); if below 700MB, pause and ask the owner to close Discord/Steam/Notion/browser from the system tray. Restore `AI_PROVIDER=gemini` immediately after e2e completes.

---

## 10. AI Assistant Rules (Gemini Free Tier)

- Default provider: `AI_PROVIDER=gemini` (`GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_THINKING_LEVEL=minimal`, `GEMINI_RPM=10`). Key lives in `.env` only. Ollama is permanently removed.
- Do NOT send a JSON schema to Gemini (caused empty ops); validate strictly on the server. On 429: return «المساعد مشغول الآن، حاول بعد دقيقة» immediately with **zero automatic retries**.
- All automated tests and e2e use `AI_PROVIDER=fake` (`conftest.py` enforces this). `python scripts/tasks.py eval-gemini` is **manual only** (consumes daily quota).
- The LLM never writes user-visible prose, code, or SQL; all UI text comes from Arabic server templates (`MESSAGES`), and report figures come strictly from server functions ending with «المصدر: …». Deterministic server rules handle guarded phrases and injection protection (`<tenant_data>`).

---

## 11. Security, Privacy & Financial Invariants

- **Database:** `FORCE ROW LEVEL SECURITY` + `tenant_id` on every tenant table; `SET LOCAL app.tenant_id` per request; non-owner `riwaq_app` role; platform tables listed in `PLATFORM_TABLES`. Append-only tables (`invoices`, `audit_log`, `config_versions`, signed XML, `ai_calls`, financial/stock/loyalty ledgers) never grant UPDATE/DELETE.
- **Routes:** Every API route declares `public` / `authenticated` / `member` / `require(...)` (`check_permissions.py` = 0).
- **Money & Concurrency:** Integer halalas only. **Never trust client-sent totals, prices, discounts, or fees** — recompute server-side from DB. Use `Idempotency-Key` and row/advisory locks (`FOR UPDATE` or `pg_advisory_xact_lock`) on orders, payments, refunds, stock, and bookings.
- **Privacy & Clean Room:** Zero third-party analytics, zero fingerprinting, zero customer IP storage beyond 14-day security logs, zero PII sent to external LLMs. Never copy code/assets/text from competitors, never hit competitor/live domains, and never mention competitor names in code/UI (`brand_sweep.py` = 0). Never claim «متوافق مع هيئة الزكاة» before passing official simulation.

---

## 12. Batch Workflow, Context Economy & Handoff

- **Batch size:** 3–5 related items per owner message. Within a batch, **never stop between items**. When the batch is finished (tested, pushed, verified, `HANDOFF.md` updated, report posted), **STOP and wait for the owner's approval** on the proposed next batch (or stop immediately if the owner writes «وقف»).
- **Context economy:** Never read `PRD_v1.md` in full; redirect long outputs to `.agent/*.txt`; run long jobs in the background without busy-polling; skip baseline `verify` at session start if `HANDOFF.md` already records a green run on `HEAD`.
- **Who watches the context meter:** The owner watches it (you cannot see it). Never stop or ask «كمّل؟» because a chat feels long. Only hand off if (1) the owner writes «سلّم», or (2) the system warns that context is nearly full / compacting — in which case finish the current item cleanly, push & verify, update `HANDOFF.md` (with full `.agent/` appendix), and report readiness for a new chat.

---

## 13. Git & Mandatory Push-Verify Loop

- **Branch:** `dev` only. Never push to `main`, never `--force`, never `--no-verify`, never commit `.env`, `.agent/`, `node_modules`, `dist`, DBs, keys, or screenshots.
- **Push-verify loop (do not exit until every condition holds):**
  1. `git status`: commit all finished work (unfinished as `WIP: ...` logged in `HANDOFF.md`). Delete nothing.
  2. Update `HANDOFF.md` (status, exact SHA + test numbers, decisions, failed attempts, exact next step, `.agent/` copy) and commit.
  3. Run `git push origin dev` (through `.githooks/pre-push` → `verify`). If anything fails, prove root cause, fix, and return to step 1.
  4. Run and paste the **LITERAL, UNSUMMARIZED** outputs in your report:
     ```cmd
     git status --short
     git rev-parse HEAD
     git fetch origin
     git rev-parse origin/dev
     git log origin/dev --oneline -5
     git ls-tree -r origin/dev --name-only | findstr /i "HANDOFF.md CLAUDE.md PRD_v1.md"
     ```
     *(In Git Bash, replace `findstr /i` with `grep -iE "HANDOFF.md|CLAUDE.md|PRD_v1.md"`.)*
  5. Confirm `git status --short` is empty, `HEAD == origin/dev`, and all 3 docs exist on `origin/dev`. Never claim «تم الرفع» without these literal outputs.

---

## 14. End-of-Batch Report Format (Arabic, Concise)

1. **المخرجات الحرفية للتحقق بعد الرفع** (Section 13 step 4 verbatim).
2. **ما أُنجز في هذه الدفعة** (item ID + commit SHA + brief summary).
3. **الأرقام الحقيقية بعد آخر تعديل كود** (`verify`, `pytest`, `ui`, `web`, Playwright e2e per browser/device, bundle size if storefront changed).
4. **ما لم يُختبر وقرارات التصميم** (honest gaps, decisions logged, untouched out-of-scope findings).
5. **«جرّبها بنفسك»** (verified by you first on `http://localhost:8080`: exact CMD commands in `C:\Users\Shaki\Downloads\riwaq\riwaq`, OTP command, URL, and exact clicks/expected result).
6. **اقتراح الدفعة التالية (3–5 بنود)** — then **STOP** and wait for the owner's approval.

---

## 15. Allowed & Forbidden Plugins / Skills

- **Allowed:** `superpowers:*` (writing-plans, test-driven-development, systematic-debugging, verification-before-completion, executing-plans), `agent-protocols:*` (planning-and-task-breakdown, code-simplify), `uxkin:no-ui-slop`, `ui-ux-behaves:*`, `vectorlab-ux-skills:*`, `audit-suite:make-interfaces-feel-better`, `frontend-design` (marketing site only), `dataviz` (ECharts + tokens), `anthropic-skills:threeui-community` (wow zones only, lazy-loaded, restyled to tokens), `anthropic-skills:animmaster-reference` (inspiration only — never copy), `design-drift:check` (never `lock`), `checkly:playwright-best-practices-for-agents`, `e2e-test-generator:e2e-write`, `qa-bug-hunter:hunt` (read-only), `review-council:review-council`, `claude-security:claude-security` / `ateam-security-audit:security-audit` (local code only), `Explore` (read-only).
- **Strictly Forbidden:** `skipper:*` (if it auto-modifies `.gitignore`/`CLAUDE.md`/`docs/`, revert with `git checkout -- <file>`, never commit, and notify the owner), `pith:*`, `wix:*`, `planetscale:*`, `posthog:*`, `product-tracking-skills:*`, `project-scaffolder:*`, `caveman:*`, `unity:*`, `fastly-*`, `brightdata-plugin:*`, `loop-and-gate-foundation:*`, `platform-skills:self-improve`, `structured-memory`, `import-memory`, `design-drift:lock`, and any deploy/DNS/VPS/production-DB tool.

---

## 16. Lessons Learned & Permanent Updates

- **Living Skill Rule:** At the end of every batch, append concise, non-duplicative lessons, patterns, and pitfalls discovered during implementation to this section and commit it with the batch close.
- **React 19 `set-state-in-effect`:** Do not call `setState` synchronously in `useEffect`; use `fetch(...).then().catch().finally()` with an `active` cleanup flag and a `tick` state counter for re-fetching.
- **i18n & JSX Lint:** Extract string-literal arrays out of JSX to module-level `const`s (`i18next/no-literal-string`), and verify `ar.json` does not already define a top-level namespace (e.g. `tools` is used by `CatalogToolsPage`) before adding a new page's keys.
- **Nginx Prerender Routing:** Use `try_files $uri $uri/index.html /index.html;` (avoid `$uri/`) so prerendered `dist/<route>/index.html` files return `200` directly without 301 directory redirects.
- **Cross-Tenant Admin Reads & Audit Log:** Under `FORCE RLS`, `platform_admin` cross-tenant reads iterate `tenants` with `bind_tenant(session, tenant_id)`, and admin audit writes must reuse `app.core.audit.record(...)` (`actor_user_id`, `entity`, `source`).
- **Windows E2E Shell Quoting:** In Playwright helpers calling `docker exec ... psql`, use `execFileSync('docker', ['exec', '-i', ...], { input: sql })` instead of inline shell-quoted strings.
- **API Client Base Path:** `apps/web/src/lib/api.ts` already prepends `/api/v1`; pass relative paths like `/billing/pay` to `api()`, never `/api/v1/...`.
- **Docker Container Paths & Nginx Upstream:** Inside `riwaq-api-1`, code runs from `/srv/app/...` (`parents[4]` raises `IndexError`); resolve repo assets with `next((p / "templates" for p in Path(__file__).resolve().parents if (p / "templates").exists()), Path("/srv/templates"))`. After rebuilding/recreating `riwaq-api-1`, restart `riwaq-web-1` so Nginx refreshes the upstream container IP.
- **Dark Mode Screenshots & Unique E2E Fixtures:** Toggle dark mode via `document.documentElement.setAttribute('data-theme', 'dark')` (not `.dark` class), and use unique titles (e.g. `Date.now()`) for persistent DB records created in multi-browser E2E specs to avoid strict-mode locator collisions.
- **API Route & Error Conventions:** Tenant context routes use `ctx: Annotated[TenantContext, Depends(require(...))]` (`ctx.db`, `ctx.principal.tenant_id`, `ctx.principal.user_id`), `audit_record(..., actor=..., source="user")`, and `AppError("PERMISSION_DENIED", status_code=403)` (never `"FORBIDDEN"` — must be a literal key in `MESSAGES`).
- **Gitignored Binary Snapshots & Pure-Arabic Device Labels:** `.gitignore` ignores `*.png` globally, so force-add committed reference snapshots with `git add -f`. Keep device connection labels in `ar.json` pure Arabic (avoid English acronyms like `USB` so `audit_arabic.py` stays at 0 violations).
- **CSP & Inline Fonts in Vite:** Vite bundles self-hosted `.woff2`/`.woff` fonts as `data:` URIs in CSS, so `nginx.conf` CSP must include `font-src 'self' data:` (otherwise Lighthouse Best Practices drops and fonts are blocked).
- **Public Token Routes & Grace Expiry:** Every public token route (e.g. `/api/v1/public/q/{token}`) must verify `tenants.status = 'active' and deleted_at is null`, and `_tenant_context` should enforce `past_due` `grace_until < now()` directly on mutations rather than waiting for a billing call.
