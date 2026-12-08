# ShopPrice — System Architecture (`ARCHITECTURE.md`)

*(Synchronized 100% with root `architecture.md`, `SPEC.md`, `render.yaml`, `schema.sql`, `SECURITY.md`, and `DEPLOYMENT.md`.)*

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    User["Store Owner (Mobile / Desktop PWA)"] -->|HTTPS / HTMX HX-Request| SW["Service Worker (sw.js)"]
    SW -->|Static Cache-First / Page Network-First| Render["Render HTTPS Proxy"]
    Render -->|Uvicorn --workers 1 --proxy-headers| API["FastAPI Backend"]
    API --> Auth["Auth / CSRF / Rate Limiter"]
    API --> Pricing["Pricing & Ceil Sub-Unit Engine"]
    API --> DB["Supabase PostgreSQL (RLS Enabled)"]
    API --> Storage["Supabase Storage (product-images)"]
    Cron["cron-job.org (10m GET /health)"] -->|Keep Render Awake| API
    API -->|6h Throttled categories.select id limit 1| DB
```

### Key Architectural Properties
- **Zero-Build Python Runtime:** FastAPI serves Jinja2 HTML pages and targeted HTMX partial fragments over Uvicorn (`--workers 1 --proxy-headers --forwarded-allow-ips="*"` on Render `singapore`, `512 MB` RAM).
- **Environment-Aware Security:** Production (`APP_ENV=production` on Render) enforces `Secure=True` cookies over HTTPS; local Raspberry Pi 4 CLI (`APP_ENV=development`) uses `Secure=False` for `http://localhost:8000`.
- **Stateless Web Tier:** Render Free Tier uses an ephemeral disk; all relational data resides in Supabase PostgreSQL and all uploaded photos reside in the private Supabase Storage `product-images` bucket. All retail and wholesale prices are computed in Indian Rupees (`₹` / INR) across `kg`, `g`, `L`, `ml`, and `pcs` units.

---

## 2. Repository & Application Module Layout

```text
ShopPrice/
├── AGENTS.md                        # Project rules & agent guidelines
├── architecture.md                  # Root architecture contract
├── render.yaml                      # Render Free Tier blueprint (shop-price, singapore, --workers 1)
├── schema.sql                       # Idempotent Supabase DDL + RLS + Storage policies
├── SECURITY.md                      # Threat model, cookies, CSRF, rate limits, upload & CSP rules
├── DEPLOYMENT.md                    # Dual-environment runbook (RPi 4 CLI + Render + cron-job.org)
├── requirements.txt                 # Python dependencies
├── docs/                            # 9 authoritative specification documents
├── scripts/                         # Automation scripts (install_skills.sh, create_gh_issue.py)
├── .agents/                         # Rules, skills, workflows, MCP config
├── .github/                         # Issue template & pr-quality-gate.yml
├── supabase/migrations/             # Initial migration history (001_initial_schema.sql)
├── app/
│   ├── main.py                      # FastAPI entry point, GET|HEAD /health, /offline, CSP middleware
│   ├── config.py                    # Pydantic BaseSettings (.env loader)
│   ├── db.py                        # Supabase client factory (anon + JWT RLS / backend service role)
│   ├── routers/
│   │   ├── home.py                  # GET / (product-name search, category pills, #product-grid swap)
│   │   ├── admin.py                 # /admin, /admin/export, /admin/categories*, /admin/log
│   │   ├── metrics.py               # /metrics (date/product filters, hike/drop/stable counts)
│   │   └── auth.py                  # /login, /register, /logout (Supabase Auth, CSRF, rate limit)
│   ├── services/
│   │   ├── pricing.py               # Unit cost, bidirectional margin/price, ceil 500/250/100 splits
│   │   ├── storage.py               # 2MB/MIME/magic-byte/Pillow validation & product-images upload
│   │   └── retry.py                 # Bounded transient network retry helper
│   ├── templates/                   # Jinja2 full pages & HTMX partial fragments
│   └── static/                      # manifest.json, sw.js, maskable icons, styles.css, app.js
└── tests/
    ├── fixtures/                    # Realistic Kirana Store mock fixtures
    ├── test_*.py                    # Unit & FastAPI endpoint tests
    └── e2e/                         # Playwright mobile & PWA verification
```

---

## 3. Request, Auth & HTMX Partial-Swap Contract (`FR-11`)

1. **HTMX Partial Swaps (`HX-Request: true`):**
   - On `GET /`, `GET /admin`, and `GET /metrics`, when `request.headers.get("HX-Request") == "true"`, the router renders **only** the targeted HTML partial (`#product-grid`, `#logs-table`, or `#metrics-results`) and returns **`Vary: HX-Request`** so browser/proxy caches never mix fragments with full pages.
   - When `HX-Request` is absent, the router returns the full Jinja2 document extending `base.html`.
2. **State Mutations (Post/Redirect/Get + CSRF):**
   - All `POST` endpoints (`/login`, `/register`, `/logout`, `/admin/categories`, `/admin/categories/{cat_id}/delete`, `/admin/log`) validate:
     1. `Origin` / `Sec-Fetch-Site` same-origin check,
     2. Synchronizer / double-submit CSRF token (`csrf_token` form field or `X-CSRF-Token` HTMX header via `hmac.compare_digest`),
     3. Authenticated user session cookie (`shopprice_access_token`, `HttpOnly=True`, `SameSite=Lax`, `Secure=(APP_ENV == "production")`) for `/admin*` and `/metrics`.
   - Successful non-HTMX `POST` mutations redirect with `303 See Other`.
3. **Database Isolation & Precision:**
   - RLS is enabled on `categories`, `products`, `purchase_logs`, and `storage.objects` (`product-images`) with explicit `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id`.
   - `purchase_logs` uses composite primary key `(purchase_date, id)`.
   - Monetary columns (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) use exact `NUMERIC(12, 2)` and `Decimal`; `margin_percent` uses `DOUBLE PRECISION` (`float` allowed); weight/volume `500`/`250`/`100` sub-unit prices round **up** via `math.ceil` to whole Indian Rupees (`₹`).

---

## 4. Keep-Alive Architecture (`FR-12`)

- **Render Free Tier Keep-Alive:** External `cron-job.org` executes `GET https://shop-price.onrender.com/health` every **10 minutes** (`*/10 * * * *`).
- **6-Hour Throttled Supabase Ping:** Inside `GET|HEAD /health`, an in-memory monotonic timestamp gate triggers at most **1** lightweight PostgREST call (`client.table("categories").select("id").limit(1).execute()`) once every **6 hours (`21,600` seconds)**, keeping Supabase Free Tier active without hitting the database on every 10-minute probe.

---

## 5. Existing Codebase vs. Authoritative Spec Deltas

The current `app/` tree (`main.py`, `config.py`, `services/`, `routers/`, `templates/`, `static/`) passes the baseline 36 unit/API tests and remains untouched during specification milestones. The following deltas are explicitly tracked in `docs/TASKS.md` for subsequent implementation issues:

| Component | Current `app/` Baseline | Target Authoritative Spec |
|---|---|---|
| **Keep-Alive (`main.py`, `keepalive.py`, `requirements.txt`)** | Uses in-process `APScheduler` (`AsyncIOScheduler`) and `GET /health` only. | Remove `APScheduler`; support `GET|HEAD /health` with 6h throttled `categories.select("id").limit(1)` driven externally by `cron-job.org`. |
| **Config (`app/config.py`)** | Defines `app_secret_key` and `keepalive_interval_minutes`. | Support `SESSION_SECRET_KEY` (with `APP_SECRET_KEY` fallback) and remove `keepalive_interval_minutes`. |
| **Sub-Unit Rounding (`app/services/pricing.py`)** | `calculate_sub_prices` uses `ROUND_HALF_UP` to 2 decimals (`CENT`). | Round `500`/`250`/`100` splits **up** using `math.ceil` to whole Indian Rupees (`₹`) for `kg`/`g`/`L`/`ml`. |
| **HTMX Partials (`home.py`, `admin.py`, `metrics.py`)** | Full-page Jinja2 responses only; no `HX-Request` partial templates yet. | Add local HTMX static asset + `HX-Request: true` partial fragment rendering (`#product-grid`, `#logs-table`, `#metrics-results`) with `Vary: HX-Request`. |
| **CSRF & Auth Cookies (`auth.py`, `admin.py`, `templates/`)** | Checks `Origin`/`Sec-Fetch-Site` only; `/logout` lacks CSRF; no hidden `csrf_token` / `X-CSRF-Token`. | Add synchronizer/double-submit CSRF tokens across all forms and HTMX requests, plus `HttpOnly`/`SameSite=Lax` protections on logout/CSRF cookies. |
| **Upload & Storage (`app/services/storage.py`)** | Validates size, MIME, and magic bytes; calls `get_public_url`. | Add `Pillow` `Image.verify()` decoding before upload and signed URL retrieval for private `product-images` bucket; add `Pillow` to `requirements.txt`. |
| **Security Headers & PWA Icons (`main.py`, `manifest.json`, `styles.css`)** | No CSP/security headers middleware yet; SVG icons instead of maskable 192/512 PNGs; `44px` nav links. | Add CSP (`script-src 'self'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, maskable 192x192/512x512 PNG icons, and WCAG AAA (`7:1+`) / `48px–56px` CSS tokens. |
