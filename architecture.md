# ShopPrice — Enterprise System Architecture

## 1. System Overview
**ShopPrice** is an enterprise-grade, Python-only **Progressive Web App (PWA)** built for Kirana Store (`ks`) price tracking. It is purpose-built for elderly and non-technical store owners, featuring high-contrast typography, large touch targets (48px+), clear visual indicators, and automatic price/margin calculations.

### Strict Architectural Constraints
- **Language & Stack**: Python 3.11+ (**FastAPI**, **Uvicorn**, **Jinja2**, **HTMX**, **Vanilla CSS/JS**). **Strictly NO React, NO Node.js, NO npm/webpack/vite.**
- **Application Type**: Installable, offline-capable **PWA** (`manifest.json` + `sw.js`).
- **Database & Auth**: **Supabase** (PostgreSQL + Auth + Storage + Row Level Security).
- **Target Runtime**: **Raspberry Pi 4 (CLI)** for local execution and testing.
- **Security**: `.env` is strictly gitignored; `SUPABASE_SERVICE_ROLE_KEY` never leaves the Python backend.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    User["Store Owner (Mobile / Desktop PWA)"] -->|HTTPS / HTMX| SW["Service Worker (sw.js)"]
    SW -->|Network-First / Cache-First| API["FastAPI Backend (Uvicorn)"]
    API --> Auth["Supabase Auth (HttpOnly Cookies)"]
    API --> Pricing["Pricing & Trend Engine"]
    API --> DB["Supabase PostgreSQL (RLS Enabled)"]
    API --> Storage["Supabase Storage (product-images)"]
    KeepAlive["APScheduler Keep-Alive (10m)"] -->|SELECT 1| DB
```

---

## 3. Directory & Module Structure

```text
ShopPrice/
├── AGENTS.md                  # Project rules & agent guidelines
├── architecture.md            # This system architecture document
├── .env.example               # Safe environment variable template
├── .gitignore                 # Blocks .env, keys, __pycache__, venv
├── requirements.txt           # Python dependencies
├── app/
│   ├── main.py                # FastAPI app, lifespan, keep-alive scheduler
│   ├── config.py              # Pydantic BaseSettings (.env loader)
│   ├── db.py                  # Supabase client initialization
│   ├── routers/
│   │   ├── home.py            # GET / (search by product name, dynamic categories)
│   │   ├── admin.py           # /admin (bulk logger, category manager, logs, CSV export)
│   │   ├── metrics.py         # /metrics (price tracker, hike/drop/stable counts)
│   │   ├── auth.py            # /login, /register, /logout (Supabase Auth + CSRF)
│   │   └── health.py          # GET /health (DB & keep-alive status)
│   ├── services/
│   │   ├── pricing.py         # Unit cost, bidirectional margin/selling, 500/250/100 sub-prices
│   │   └── storage.py         # Image MIME/size validation & Supabase Storage upload
│   ├── templates/
│   │   ├── base.html          # Shell, navigation, PWA manifest & SW registration
│   │   ├── home.html          # Search bar, dynamic category pills, product cards
│   │   ├── admin.html         # Auto-adjusting purchase form & filterable logs table
│   │   ├── metrics.html       # Date-filtered product price history & hike/drop summary
│   │   └── auth.html          # Elderly-friendly Login / Registration
│   └── static/
│       ├── manifest.json      # PWA manifest
│       ├── sw.js              # Service worker (offline fallback & asset caching)
│       ├── css/styles.css     # Senior-designer high-contrast CSS
│       └── js/app.js          # Minimal vanilla JS (bidirectional margin/price & SW)
└── tests/
    ├── test_pricing.py        # Unit tests for pricing & trend math
    ├── test_api.py            # FastAPI endpoint tests
    └── e2e/
        └── test_pwa.py        # Playwright E2E & PWA verification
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
        text name
        uuid category_id FK
        text image_url
        text unit_type
        boolean is_weight_based
        uuid user_id FK
        timestamptz created_at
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
        numeric margin_percent
        numeric selling_price_per_unit
        numeric previous_unit_price
        text price_trend
        uuid user_id FK
        timestamptz created_at
    }
```

### Security & RLS Policies
- **Composite Primary Key `(purchase_date, id)`** on `purchase_logs`: `purchase_date` is part of the primary key while allowing multiple items to be logged on the same date without collisions.
- **Row Level Security (RLS)**: Enabled on `categories`, `products`, and `purchase_logs` with explicit `auth.uid() = user_id` policies.
- **Authentication**: Supabase Auth with `HttpOnly`, `SameSite=Lax` session cookies, CSRF tokens on state-changing forms, and rate limiting on auth routes.
- **Keep-Alive**: `APScheduler` runs a lightweight `SELECT 1` health check every 10 minutes so the Supabase project never goes idle or sleeps.

---

## 5. Core Business Logic (`app/services/pricing.py`)
1. **Unit Cost**: `unit_cost = vendor_bulk_price / quantity_per_bulk`
2. **Bidirectional Margin ↔ Selling Price**:
   - Given `margin_percent`: `selling_price = unit_cost * (1 + margin_percent / 100)`
   - Given `selling_price`: `margin_percent = ((selling_price - unit_cost) / unit_cost) * 100`
3. **Sub-Unit Pricing (Weight/Volume)**:
   - `500` (half unit): `selling_price * 0.50`
   - `250` (quarter unit): `selling_price * 0.25`
   - `100` (tenth unit): `selling_price * 0.10`
4. **Price Trend Detection**:
   - Compares `unit_cost` against `previous_unit_price` from the most recent prior `purchase_date` for that product: `hike` (`>`), `drop` (`<`), or `stable` (`==`).

---

## 6. Verification & Deployment
- **Unit & API Tests**: `pytest tests/ -v`
- **E2E & PWA Tests**: `pytest tests/e2e/ -v` (Playwright)
- **Code Review**: CodeRabbit CLI review before any commit.
- **Raspberry Pi 4 CLI**: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- **GitHub**: No `git push` without explicit user authorization.
