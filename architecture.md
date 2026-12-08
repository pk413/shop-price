# ShopPrice — Enterprise System Architecture

## 1. System Overview
**ShopPrice** is a Python-only **Progressive Web App (PWA)** built for Indian Kirana Store (`₹` / INR) price tracking. It is purpose-built for elderly and non-technical store owners, featuring WCAG AAA (7:1+) high-contrast typography, `48px–56px` touch targets, `tabular-nums` prices, color+icon+text trend badges, and automatic wholesale-to-retail pricing math.

### Strict Architectural Constraints
- **Language & Stack**: Python 3.11+ (`3.11.11` pinned on Render; `3.13.5` supported on Raspberry Pi 4 CLI) with **FastAPI**, **Uvicorn**, **Jinja2**, **HTMX**, **Vanilla CSS**, and minimal **Vanilla JS**. **Strictly NO React, NO Node.js, NO `package.json`, NO `npm`/`webpack`/`vite`.**
- **Application Type**: Installable, offline-capable **PWA** (`manifest.json` with maskable 192px/512px icons + `sw.js` with `/offline` fallback).
- **Database, Auth & Storage**: **Supabase** Free Tier (PostgreSQL + Auth + Storage `product-images` bucket + Row Level Security).
- **Production Hosting (100% Free Tier)**: **Render Free Tier** (`render.yaml`, `name: shop-price`, `region: singapore`, `512 MB` RAM, `750` free hours/month, ephemeral disk, automatic HTTPS, `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"`).
- **Local Dev & Testing**: **Raspberry Pi 4 (CLI)** on `http://localhost:8000` (`APP_ENV=development` with `Secure=False` cookies; Render uses `APP_ENV=production` with `Secure=True` cookies).
- **Security**: `.env` is strictly gitignored and never read/exposed; `SUPABASE_SERVICE_ROLE_KEY` never leaves the Python backend.

---

## 2. High-Level Architecture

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

---

## 3. Directory & Module Structure

```text
ShopPrice/
├── AGENTS.md                        # Project rules & agent guidelines
├── architecture.md                  # This system architecture document
├── render.yaml                      # Render Free Tier blueprint (singapore, --workers 1)
├── schema.sql                       # Idempotent Supabase PostgreSQL DDL + RLS + Storage policies
├── SECURITY.md                      # Threat model, cookies, CSRF, rate limits, upload & CSP rules
├── DEPLOYMENT.md                    # Dual-environment runbook (RPi 4 CLI + Render + cron-job.org)
├── .env.example                     # Safe environment variable placeholders
├── .gitignore                       # Blocks .env, keys, __pycache__, .venv, Playwright outputs
├── requirements.txt                 # Python dependencies
├── docs/                            # 9 authoritative specification documents
├── scripts/                         # Automation scripts (install_skills.sh, create_gh_issue.py)
├── .agents/                         # Project rules, skills, workflows, MCP config
├── .github/                         # Issue template & PR quality gate workflow
├── supabase/migrations/             # Migration history (001_initial_schema.sql)
├── app/
│   ├── main.py                      # FastAPI app, /health (GET|HEAD), /offline, security headers
│   ├── config.py                    # Pydantic BaseSettings (.env loader)
│   ├── db.py                        # Supabase client initialization
│   ├── routers/
│   │   ├── home.py                  # GET / (search by product name, dynamic category pills)
│   │   ├── admin.py                 # /admin, /admin/export, /admin/categories*, /admin/log
│   │   ├── metrics.py               # /metrics (date/product filter, hike/drop/stable counts)
│   │   └── auth.py                  # /login, /register, /logout (Supabase Auth + CSRF + rate limit)
│   ├── services/
│   │   ├── pricing.py               # Unit cost, bidirectional margin/price, ceil 500/250/100 splits
│   │   ├── storage.py               # 2MB/MIME/magic-byte/Pillow validation & product-images upload
│   │   └── retry.py                 # Transient Supabase request retry helper
│   ├── templates/                   # Jinja2 pages & HTMX partial fragments
│   └── static/                      # manifest.json, sw.js, icons, styles.css, app.js
└── tests/
    ├── test_*.py                    # Unit & FastAPI endpoint tests
    └── e2e/                         # Playwright mobile & PWA verification
```

---

## 4. Database Schema & Security (Supabase PostgreSQL)

```mermaid
erDiagram
    categories ||--o{ products : categorizes
    products ||--o{ purchase_logs : logs
    categories {
        uuid id PK
        text name UK
        uuid user_id FK
        timestamptz created_at
    }
    products {
        uuid id PK
        text name UK
        uuid category_id FK
        text image_url
        text unit_type
        boolean is_weight_based
        uuid user_id FK
        timestamptz created_at
        timestamptz updated_at
    }
    purchase_logs {
        date purchase_date PK
        uuid id PK
        uuid product_id FK
        text vendor_name
        text bulk_format
        numeric vendor_bulk_price
        numeric quantity_per_bulk
        numeric unit_cost_price
        double_precision margin_percent
        numeric selling_price_per_unit
        numeric previous_unit_price
        text price_trend
        uuid user_id FK
        timestamptz created_at
    }
```

### Security, RLS & Keep-Alive Contracts
- **Numeric Precision**: All monetary columns (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) and `quantity_per_bulk` use exact `NUMERIC` (`NUMERIC(12, 2)` / `NUMERIC(12, 3)`). `margin_percent` uses `DOUBLE PRECISION` (`CHECK (margin_percent >= -100)`).
- **Composite Primary Key `(purchase_date, id)`** on `purchase_logs`: Allows multiple purchase logs on the same date while enforcing uniqueness and efficient date-ordered queries.
- **Row Level Security (RLS)**: Enabled on `categories`, `products`, `purchase_logs`, and `storage.objects` (`product-images` bucket) with explicit `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id` (and `(select auth.uid())::text = (storage.foldername(name))[1]` for storage objects).
- **Authentication & CSRF**: Supabase Auth with `HttpOnly=True`, `SameSite=Lax`, `Secure=(APP_ENV == "production")` cookies, form CSRF tokens + `X-CSRF-Token` HTMX headers + `Origin`/`Sec-Fetch-Site` validation, and 10 req/min/IP sliding-window rate limiting on `/login` and `/register`.
- **Keep-Alive (No `APScheduler`)**: `APScheduler` is excluded from the target runtime to preserve Render's 512 MB RAM ceiling. External **`cron-job.org`** pings `GET https://shop-price.onrender.com/health` every 10 minutes, and `GET|HEAD /health` triggers at most one throttled Supabase PostgREST read (`categories` `select("id").limit(1)`) every 6 hours. *(Note: existing `app/main.py` still runs `APScheduler` and is scheduled for removal/alignment in `docs/TASKS.md` `TASK-01`.)*

---

## 5. HTMX Partial-Swap Contract & Pricing Logic

### HTMX (`HX-Request`) Contract
- Requests containing `HX-Request: true` return targeted HTML fragments (such as `#product-grid`, `#logs-table`, or `#metrics-results`) with `Vary: HX-Request`.
- Standard browser requests (without `HX-Request: true`) return full Jinja2 pages or `303 See Other` Post/Redirect/Get (PRG) redirects.

### Core Business Logic (`app/services/pricing.py`)
1. **Unit Cost**: `unit_cost = vendor_bulk_price / quantity_per_bulk` (with `sheets` format using `num_sheets * items_per_sheet`).
2. **Bidirectional Margin ↔ Selling Price**:
   - Given `margin_percent` (float allowed): `selling_price = unit_cost * (1 + margin_percent / 100)`
   - Given `selling_price` (`NUMERIC(12, 2)`): `margin_percent = ((selling_price - unit_cost) / unit_cost) * 100`
3. **Sub-Unit Pricing (Weight/Volume `kg`, `g`, `L`, `ml`)**:
   - Rounded **up** to whole rupees (`₹`) using `math.ceil` on `Decimal` multiplication so counter clerks never deal with fractional paise *(note: existing `app/services/pricing.py` still uses `ROUND_HALF_UP` and is scheduled for `math.ceil` alignment in `docs/TASKS.md` `TASK-03`)*:
     - `500` (half unit): `math.ceil(selling_price * Decimal("0.50"))`
     - `250` (quarter unit): `math.ceil(selling_price * Decimal("0.25"))`
     - `100` (tenth unit): `math.ceil(selling_price * Decimal("0.10"))`
   - Count-based (`pcs`) products omit sub-unit splits (`{}`).
4. **Price Trend Detection**:
   - Compares `unit_cost` against `previous_unit_price` from the most recent prior `purchase_date` for `(user_id, product_id)`: `hike` (`>`), `drop` (`<`), or `stable` (`==` or no prior purchase).

---

## 6. Verification & Deployment
- **Unit & API Tests**: `PYTHONPATH=. .venv/bin/pytest tests/ -v --ignore=tests/e2e`
- **E2E & PWA Tests**: `PYTHONPATH=. .venv/bin/pytest tests/e2e/ -v` (Playwright)
- **Code Review**: `PATH="$HOME/.local/bin:$PATH" coderabbit review --plain` before any commit.
- **Raspberry Pi 4 CLI**: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **Render Production**: Deployed via `render.yaml` (`singapore`, `--workers 1 --proxy-headers --forwarded-allow-ips="*"`).
- **GitHub**: Never commit `.env` or run `git push` without explicit user authorization.
