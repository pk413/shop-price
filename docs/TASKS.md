# ShopPrice — Dependency-Ordered Implementation Backlog (`docs/TASKS.md`)

**Repository:** `pk413/shop-price`  
**GitHub Project:** `#2` (`--owner pk413`)  
**Issue Automation:** Every task below maps **1-to-1 to a single GitHub Issue** structured for `.github/ISSUE_TEMPLATE/shopprice-issue.yml` and created via `scripts/create_gh_issue.py`.

---

## Backlog Dependency Graph

```text
TASK-01 (Config & Keep-Alive: Remove APScheduler, add GET|HEAD /health 6h throttle)
   ├──▶ TASK-02 (Schema Migration 002: Sync 001_initial_schema.sql with schema.sql & RLS)
   ├──▶ TASK-03 (Pricing Engine: math.ceil 500/250/100 splits & Decimal NUMERIC payloads)
   ├──▶ TASK-04 (Security Core: CSRF tokens, X-CSRF-Token, CSP headers, RLS-only CRUD JWT)
   │       └──▶ TASK-05 (Storage Hardening: Pillow verify() + private bucket signed URLs)
   ├──▶ TASK-06 (HTMX Partial Swaps: Self-hosted htmx.min.js + HX-Request fragments)
   └──▶ TASK-07 (PWA Icons & Elderly Kirana UI Polish: Maskable PNGs, WCAG AAA, 48-56px targets)
           └──▶ TASK-08 (Full Kirana Fixtures, Unit/API Regression & Playwright Mobile/PWA E2E Gate)
```

---

## TASK-01 — `[FR-12] Remove APScheduler & Implement 6h Throttled GET|HEAD /health`

- **FR Reference:** `FR-12` (`TASK-01`)
- **Target Area:** `Infra / CI & Render` (`Backend / FastAPI`)
- **Dependencies:** None (baseline infra alignment)
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-12] Remove APScheduler & Implement 6h Throttled GET|HEAD /health" \
    --label "infra" --label "backend" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Remove `apscheduler` from `requirements.txt`, `app/main.py` lifespan, `app/services/keepalive.py`, and `KEEPALIVE_INTERVAL_MINUTES` usage in `app/config.py` to conserve Render's 512 MB RAM ceiling.
  - Add `session_secret_key` to `app/config.py` (with backward-compatible fallback to `app_secret_key`).
  - Update `/health` in `app/main.py` to accept both `GET` and `HEAD`, return HTTP `200`, and run at most one throttled Supabase read (`categories.select("id").limit(1)`) every `21,600` seconds (6 hours) for `cron-job.org` 10-minute probes.
- **Acceptance Criteria:**
  - **Given** `APP_ENV=production` on Render (`--workers 1`), **when** `GET /health` or `HEAD /health` is called every 10 minutes, **then** HTTP `200` is returned immediately and Supabase `categories.select("id").limit(1)` executes at most once per 6 hours.
  - **Given** `SESSION_SECRET_KEY` is set without `APP_SECRET_KEY`, **when** `get_settings()` initializes, **then** settings load cleanly without error.
  - `apscheduler` is absent from `requirements.txt` and runtime imports.
- **Mock Data / Test Scenarios:**
  - `tests/test_keepalive.py`: Mock monotonic clock at `t=0`, `t=600` (10m), `t=21601` (6h+1s) and assert DB read count is `1`, `1`, `2`.
  - Verify `HEAD /health` returns status `200` and empty body; `GET /health` returns JSON `{"status": "ok", ...}`.
- **Definition of Done:**
  - `ruff check .` passes; `pytest tests/ -v --ignore=tests/e2e` passes; `coderabbit review --plain --base main` reports zero critical/high issues; PR opened referencing `Closes #<NUM>`.

---

## TASK-02 — `[DB] Add Migration 002 Syncing Supabase RLS, Numeric Checks & Storage Bucket`

- **FR Reference:** `FR-04`, `FR-06`, `FR-07`, `FR-08` (`TASK-02`)
- **Target Area:** `Database / Supabase RLS`
- **Dependencies:** `TASK-01`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[DB] Add Migration 002 Syncing Supabase RLS, Numeric Checks & Storage Bucket" \
    --label "database" --label "security" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Preserve `supabase/migrations/001_initial_schema.sql` intact and add idempotent `supabase/migrations/002_align_schema_and_rls.sql` matching root `schema.sql`:
    - Add `UNIQUE (user_id, name)` and `unit_type` `CHECK` constraint on `products`, plus `idx_products_category_id` and `idx_categories_user_name`.
    - Alter `purchase_logs.margin_percent` to `DOUBLE PRECISION CHECK (margin_percent >= -100)` while keeping all monetary prices `NUMERIC(12,2)` / `NUMERIC(12,3)`.
    - Replace coarse `FOR ALL USING (auth.uid() = user_id)` policies with explicit `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id`.
    - Add `product-images` bucket (`2097152` bytes, JPEG/PNG/WebP) and `storage.objects` RLS policies.
- **Acceptance Criteria:**
  - **Given** `002_align_schema_and_rls.sql` is applied on top of `001_initial_schema.sql`, **when** inspected statically or executed twice in Postgres, **then** it is 100% idempotent, enables RLS on all 3 tables + `storage.objects`, uses `(select auth.uid()) = user_id`, and never uses `FLOAT` for prices.
- **Mock Data / Test Scenarios:**
  - Extend `tests/test_schema_migration.py` to assert `schema.sql` and `002_align_schema_and_rls.sql` preserve `PRIMARY KEY (purchase_date, id)`, `(select auth.uid())`, `product-images`, and `NUMERIC` monetary columns.
- **Definition of Done:**
  - `ruff check .` and `pytest tests/ -v --ignore=tests/e2e` pass; CodeRabbit SQL/RLS review clean; PR opened without merging.

---

## TASK-03 — `[FR-03][FR-07] Enforce math.ceil Sub-Unit Splits & Exact Decimal Serialization`

- **FR Reference:** `FR-03`, `FR-07` (`TASK-03`)
- **Target Area:** `Backend / FastAPI`
- **Dependencies:** `TASK-01`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-03][FR-07] Enforce math.ceil Sub-Unit Splits & Exact Decimal Serialization" \
    --label "backend" --label "pricing" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Update `app/services/pricing.py` `calculate_sub_prices()` so weight/volume items (`kg`, `g`, `L`, `ml`) round `500`, `250`, and `100` sub-unit prices **up** to whole rupees using `math.ceil` (`int`/`Decimal` whole `₹`), while `pcs` returns `{}`.
  - Update `app/routers/home.py` to format sub-unit splits cleanly as whole-rupee values (`₹33`, `₹17`, `₹7`) while keeping unit selling price formatted to 2 decimals (`₹64.90`).
  - Update `app/routers/admin.py` `POST /admin/log` to serialize `Decimal` monetary columns (`vendor_bulk_price`, `quantity_per_bulk`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) as exact decimal strings (`str(...)`) rather than `float(...)` when inserting to PostgREST `NUMERIC`, while permitting `float` for `margin_percent`.
- **Acceptance Criteria:**
  - **Given** `Sona Masoori Rice` (`kg`) at `₹64.90/kg`, **when** `calculate_sub_prices` runs, **then** it returns `{"500": Decimal("33"), "250": Decimal("17"), "100": Decimal("7")}`.
  - **Given** `Toor Dal` (`kg`, `30 kg` bag @ `₹3,600.00`, `margin = 12.5%`), **when** logged, **then** `unit_cost = ₹120.00`, `selling_price = ₹135.00`, and sub-units equal `68` / `34` / `14`.
  - **Given** `Parle-G Gold Biscuits` (`pcs`) at `₹10.00/pc`, **when** `calculate_sub_prices(..., is_weight_based=False)` runs, **then** it returns `{}`.
- **Mock Data / Test Scenarios:**
  - Implement all 10 pricing vectors `PV-01`..`PV-10` from `docs/ACCEPTANCE_CRITERIA.md` in `tests/test_pricing.py` and `tests/test_home.py`.
- **Definition of Done:**
  - `ruff check .` passes; `pytest tests/ -v --ignore=tests/e2e` passes; CodeRabbit review clean; PR opened.

---

## TASK-04 — `[FR-04][FR-05] Add CSRF Form/Header Tokens, Security Headers & RLS JWT Enforcement`

- **FR Reference:** `FR-04`, `FR-05` (`TASK-04`)
- **Target Area:** `Backend / FastAPI`
- **Dependencies:** `TASK-01`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-04][FR-05] Add CSRF Form/Header Tokens, Security Headers & RLS JWT Enforcement" \
    --label "security" --label "backend" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Implement synchronizer/double-submit CSRF token generation (`secrets.token_urlsafe`) and constant-time validation (`hmac.compare_digest`) across all state-changing `POST` routes (`/login`, `/register`, `/logout`, `/admin/categories`, `/admin/categories/{cat_id}/delete`, `/admin/log`), accepting either `csrf_token` form field or `X-CSRF-Token` HTMX header alongside existing `Origin`/`Sec-Fetch-Site` checks.
  - Inject `csrf_token` into `auth.html`, `admin.html`, `base.html` (`<meta name="csrf-token">`), and configure `htmx:configRequest` in `app/static/js/app.js` to send `X-CSRF-Token`.
  - Add FastAPI response middleware in `app/main.py` setting `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
  - Remove `use_service_role=True` from `app/routers/metrics.py` and `app/routers/admin.py` `_get_authed_client` so all authenticated user CRUD executes strictly with the user's JWT under Supabase RLS.
- **Acceptance Criteria:**
  - **Given** a `POST` to `/admin/categories` or `/admin/log` without a matching `csrf_token` or `X-CSRF-Token`, **when** submitted, **then** HTTP `403` is returned and no DB write occurs.
  - **Given** `GET /` or `GET /login`, **when** response headers are inspected, **then** `Content-Security-Policy` (`script-src 'self'; object-src 'none'; frame-ancestors 'none'`) and `X-Content-Type-Options: nosniff` are present.
  - **Given** `GET /metrics` or `GET /admin`, **when** querying Supabase, **then** `get_supabase_client(use_service_role=False, access_token=...)` is used exclusively.
- **Mock Data / Test Scenarios:**
  - `tests/test_auth_security.py`: Test missing CSRF token (`403`), invalid `X-CSRF-Token` (`403`), `Sec-Fetch-Site: cross-site` (`403`), 11th `/login` attempt in 60s (`429`), and CSP header presence.
- **Definition of Done:**
  - `ruff check .` and `pytest tests/ -v --ignore=tests/e2e` pass; CodeRabbit security review reports zero findings; PR opened.

---

## TASK-05 — `[FR-08] Add Pillow Image Verification & Private Signed-URL Access`

- **FR Reference:** `FR-08` (`TASK-05`)
- **Target Area:** `Backend / FastAPI`
- **Dependencies:** `TASK-04`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-08] Add Pillow Image Verification & Private Signed-URL Access" \
    --label "security" --label "backend" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Add `pillow>=10.4.0` to `requirements.txt` (compatible with Python 3.11.11 Render and Python 3.13.5 RPi 4).
  - Update `app/services/storage.py` to run `PIL.Image.open(BytesIO(content)).verify()` after size (`<= 2 MB`), MIME (`image/jpeg`, `image/png`, `image/webp`), and magic-byte validation to reject polyglots and corrupted images.
  - Replace `get_public_url(object_path)` with private `product-images` bucket handling (`create_signed_url` or persisted `{user_id}/{uuid}.{ext}` object key resolved to short-lived signed URLs on read) so private bucket `public = false` works cleanly in production.
- **Acceptance Criteria:**
  - **Given** a file with valid `\x89PNG\r\n\x1a\n` prefix followed by garbage non-image bytes, **when** uploaded to `POST /admin/log`, **then** Pillow verification fails and `POST /admin/log` returns HTTP `400` without touching Supabase Storage.
  - **Given** a valid 1x1 PNG (`< 2 MB`), **when** uploaded, **then** `storage.from_("product-images").upload(...)` writes to `{user_id}/{uuid}.png` and resolves a valid signed URL.
- **Mock Data / Test Scenarios:**
  - `tests/test_storage.py`: Generate real in-memory PNG/JPEG/WebP bytes via Pillow + polyglot corrupt PNG + 2.1 MB buffer + SVG upload.
- **Definition of Done:**
  - `ruff check .` and `pytest tests/ -v --ignore=tests/e2e` pass; CodeRabbit review clean; PR opened.

---

## TASK-06 — `[FR-11] Self-Host HTMX & Implement HX-Request Partial Fragments`

- **FR Reference:** `FR-11`, `FR-02`, `FR-09`, `FR-10` (`TASK-06`)
- **Target Area:** `Frontend / Jinja2 + HTMX + CSS`
- **Dependencies:** `TASK-03`, `TASK-04`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-11] Self-Host HTMX & Implement HX-Request Partial Fragments" \
    --label "frontend" --label "htmx" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Vendor pinned `htmx.min.js` directly in `app/static/js/htmx.min.js` (zero Node.js/npm; satisfies CSP `script-src 'self'`) and include it in `app/templates/base.html`.
  - Extract reusable partial templates (`app/templates/partials/product_grid.html`, `logs_table.html`, `metrics_results.html`) and update `app/routers/{home,admin,metrics}.py` to inspect `request.headers.get("HX-Request") == "true"`:
    - Return targeted fragment HTML + `Vary: HX-Request` header for HTMX swaps.
    - Preserve full-page Jinja2 rendering and `303` PRG redirects for non-HTMX requests.
  - Wire `hx-get`, `hx-trigger="input changed delay:300ms, search"`, `hx-target="#product-grid"`, and `hx-push-url="true"` on Home search/category pills, Admin log filters, and Metrics filters.
- **Acceptance Criteria:**
  - **Given** `GET /?q=Rice` with header `HX-Request: true`, **when** fastAPI responds, **then** response contains `#product-grid` without `<html>`/`<body>` tags and sets `Vary: HX-Request`.
  - **Given** `GET /?q=Rice` without `HX-Request`, **when** FastAPI responds, **then** full `home.html` with `base.html` navigation renders and `Vary: HX-Request` is still set for cache correctness.
- **Mock Data / Test Scenarios:**
  - `tests/test_home.py`, `tests/test_admin.py`, `tests/test_metrics.py`: Assert both `HX-Request: true` partial fragment responses and full-page responses using Kirana rice/dal/oil fixtures.
- **Definition of Done:**
  - `ruff check .` and `pytest tests/ -v --ignore=tests/e2e` pass; CodeRabbit review clean; PR opened.

---

## TASK-07 — `[FR-01][UI] Add Maskable PWA PNG Icons & WCAG AAA Elderly Kirana CSS Tokens`

- **FR Reference:** `FR-01`, `FR-02`, `FR-10` (`TASK-07`)
- **Target Area:** `PWA / Service Worker` (`Frontend / Jinja2 + HTMX + CSS`)
- **Dependencies:** `TASK-06`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[FR-01][UI] Add Maskable PWA PNG Icons & WCAG AAA Elderly Kirana CSS Tokens" \
    --label "pwa" --label "ui" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Generate real `app/static/icons/icon-192.png`, `app/static/icons/icon-512.png`, and `apple-touch-icon.png` (high-contrast `#143628` forest + `#FAF8F5` ₹ emblem with safe maskable padding) and update `app/static/manifest.json` with `"purpose": "any maskable"`.
  - Add `<link rel="apple-touch-icon">`, `<meta name="apple-mobile-web-app-capable" content="yes">`, and `<meta name="apple-mobile-web-app-status-bar-style" content="default">` in `app/templates/base.html`.
  - Upgrade `app/static/css/styles.css` & templates: enforce WCAG AAA `7:1+` ink tokens (`#111827` text, `#334155` secondary text, `#143628` forest primary, `#7F1D1D` hike, `#14532D` drop, `#1E293B` stable), `18px+` body, `24px+` `font-variant-numeric: tabular-nums` prices, `48px–56px` touch targets on all buttons/pills/bottom-nav links, accessible `▲ Hike` / `▼ Drop` / `● Stable` badges, and enhanced `/offline` retry button.
  - Bump `CACHE_NAME` in `app/static/sw.js` (e.g., `shopprice-v2`) and pre-cache `/static/js/htmx.min.js` + icons.
- **Acceptance Criteria:**
  - **Given** Playwright opens `/` at `390x844`, **when** checking PWA & WCAG AAA metrics, **then** `/static/icons/icon-192.png` and `icon-512.png` load HTTP `200`, bottom nav links and category pills measure `>= 48px` tall, prices use `>= 24px` + `tabular-nums`, and contrast ratio is `>= 7:1`.
  - **Given** Playwright sets `offline=True`, **when** navigating to an uncached route, **then** `/offline` displays clearly with a working `48px+` Retry button.
- **Mock Data / Test Scenarios:**
  - Render Home with 6 Kirana items (`Sona Masoori Rice`, `Toor Dal`, `Sunflower Oil`, `Turmeric`, `Parle-G`, `Clinic Plus Sachet`) and verify zero horizontal scroll at `390x844`.
- **Definition of Done:**
  - `impeccable` UI audit passes; `ruff check .` and `pytest` pass; CodeRabbit review clean; PR opened.

---

## TASK-08 — `[QA] Add Kirana Fixture Suite & Playwright Mobile/PWA E2E Regression Gate`

- **FR Reference:** `FR-01`..`FR-12` (`TASK-08`)
- **Target Area:** `Tests / Playwright E2E`
- **Dependencies:** `TASK-02`, `TASK-03`, `TASK-04`, `TASK-05`, `TASK-06`, `TASK-07`
- **CLI Command:**
  ```bash
  python3 scripts/create_gh_issue.py \
    --title "[QA] Add Kirana Fixture Suite & Playwright Mobile/PWA E2E Regression Gate" \
    --label "tests" --label "e2e" --status Ready --body-file -
  ```
- **Summary (Code Delta):**
  - Create shared realistic Kirana mock fixtures under `tests/fixtures/kirana_catalog.py` (INR `₹` prices, `kg`/`g`/`L`/`ml`/`pcs`, `bag`/`box`/`sheets`/`pieces`, multi-date trend history).
  - Expand `tests/e2e/test_pwa_e2e.py` using Playwright (`390x844` mobile viewport) to verify:
    - PWA manifest + service worker registration + offline `/offline` fallback.
    - HTMX live product search (`#product-grid`), vendor-name non-match rule, and `500`/`250`/`100` `math.ceil` display.
    - Elderly Kirana computed style checks (`>= 48px` touch targets, `>= 18px` body, `>= 24px` `tabular-nums` prices, zero horizontal overflow).
    - Full owner workflow (login → category create → purchase log in margin & sheets mode → metrics badges → CSV export → logout) with mocked Supabase client.
- **Acceptance Criteria:**
  - **Given** a clean Raspberry Pi 4 `.venv` or GitHub Actions `pr-quality-gate.yml` runner, **when** `ruff check .`, `pytest tests/ -v --ignore=tests/e2e`, and `pytest tests/e2e/ -v` run, **then** 100% of unit, API, security, and Playwright mobile/PWA E2E tests pass without live Supabase credentials.
- **Mock Data / Test Scenarios:**
  - Uses full Kirana dataset from `docs/DATABASE_SCHEMA.md` §6 and `PV-01`..`PV-10` from `docs/ACCEPTANCE_CRITERIA.md` §2.
- **Definition of Done:**
  - All CI gate checks green (`ruff`, `pytest`, Playwright E2E); `coderabbit review --plain --base main` clean; PR opened to `main` (never auto-merged).
