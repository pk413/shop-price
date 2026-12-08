# ShopPrice — Technology Stack & Free-Tier Quotas (`TECH_STACK.md`)

## 1. Runtime & Language Standard (Python-Only)

| Layer | Technology | Version / Pinning | Rationale |
|---|---|---|---|
| **Language** | Python | **`3.11.11`** (Render `PYTHON_VERSION`), **`3.13.5`** (Raspberry Pi 4 CLI) | Single-language runtime; eliminates Node.js build memory overhead. |
| **Web Framework** | FastAPI | `>= 0.115.0` | Fast ASGI routing, typed query/form validation, clean dependency injection. |
| **ASGI Server** | Uvicorn (`uvicorn[standard]`) | `>= 0.32.0` | Low-memory production serving with `--workers 1 --proxy-headers --forwarded-allow-ips="*"`. |
| **Templates** | Jinja2 | `>= 3.1.4` | Auto-escaped server-rendered HTML pages and targeted HTMX partial fragments. |
| **Dynamic UI** | HTMX (self-hosted in `app/static/js/`) | `2.x` minified local asset | Partial DOM swaps (`#product-grid`, `#logs-table`, `#metrics-results`) without JS frameworks or external script CDNs. |
| **Styling & Client JS** | Vanilla CSS3 + minimal Vanilla JS | Standard Web APIs | WCAG AAA (`7:1+`) tokens, `tabular-nums` INR (`₹`) prices, bidirectional margin calculator, service worker registration. |
| **Pricing & Domain Math** | Python `Decimal` + `math.ceil` | Standard Library | Exact `NUMERIC` monetary pricing in INR (`₹`) across `kg`, `g`, `L`, `ml`, and `pcs`, with `math.ceil` whole-rupee `500`/`250`/`100` splits (`DOUBLE PRECISION` float allowed for `margin_percent`). |
| **PWA Layer** | Web App Manifest + Service Worker | `/static/manifest.json`, `/static/sw.js` | Standalone installability (Android/iOS), maskable `192x192` & `512x512` icons, `/offline` fallback. |
| **Database / Auth / Storage** | Supabase (`supabase` Python SDK) | `>= 2.9.0` | Managed PostgreSQL with RLS, Supabase Auth, and `product-images` private Storage bucket. |
| **Config & Forms** | `pydantic-settings`, `python-multipart` | `>= 2.6.0`, `>= 0.0.12` | Typed `.env` loading and multipart upload parsing for `product_image`. |
| **Image Verification** | `Pillow` (`PIL`) | `>= 10.4.0` (target addition) | In-memory `Image.open(...).verify()` decoding after magic-byte check to block polyglot files. |
| **Linting & Testing** | `ruff`, `pytest`, `httpx`, `playwright` | `ruff >= 0.7`, `pytest >= 8.3`, `httpx >= 0.27`, `playwright >= 1.48` | Fast static lint, unit/API tests, and headless Chromium mobile/PWA E2E verification on RPi 4 & GitHub Actions. |

---

## 2. Explicit Removal of `APScheduler`

- **Legacy State:** The initial `requirements.txt` (`apscheduler>=3.10.4`), `app/services/keepalive.py`, and `app/main.py` lifespan hooks included an in-process `AsyncIOScheduler`.
- **Target Specification:** **`APScheduler` MUST be excluded from the target runtime (`requirements.txt`, `app/main.py`, `app/config.py`)**.
- **Replacement Architecture:**
  1. External **`cron-job.org` (Free Tier)** invokes `GET https://shop-price.onrender.com/health` every **10 minutes** to prevent Render Free Tier inactivity spin-down.
  2. `GET|HEAD /health` executes a **6-hour throttled** (`21,600` seconds) lightweight Supabase PostgREST read (`categories.select("id").limit(1)`) so Supabase Free Tier never auto-pauses while avoiding redundant DB calls on every 10-minute probe.
- **Why:** Removing `APScheduler` eliminates background scheduler threads, reduces idle RSS memory inside Render's `512 MB` RAM limit, and cleanly handles single-worker restarts.

---

## 3. Strictly Forbidden Technologies

The following technologies are prohibited anywhere in `/home/pi/ShopPrice` (verified by `.github/workflows/pr-quality-gate.yml` and local audits):

- **Frontend JS Frameworks / Toolchains:** React, Next.js, Vue, Svelte, Angular, `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `node_modules/`, `npm`, `npx`, `webpack`, `vite`, `esbuild`, `*.jsx`, `*.tsx`.
- **Unbounded Background Schedulers:** `APScheduler`, Celery, Redis brokers, or multi-worker Uvicorn configs (`--workers > 1`) on Render Free Tier.
- **Local Persistent State in Production:** SQLite files, local disk image folders, or local session JSON files (Render Free Tier disk is ephemeral).
- **Unsafe Monetary Types:** `FLOAT`, `REAL`, or `DOUBLE PRECISION` for monetary price columns (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`).

---

## 4. Free-Tier Platform Quotas & Budget

| Service | Plan | Hard Quota | ShopPrice Headroom & Safeguards |
|---|---|---|---|
| **Render** | Free Web Service (`singapore`) | `512 MB` RAM, `750` hours/month, `0.1` CPU, 15m idle sleep, ephemeral disk | `--workers 1`, no `APScheduler`, zero Node runtime; 1 service awake 24×31 uses `744 h/mo` (`<= 750 h`); all files in Supabase. |
| **Supabase** | Free Plan (`ap-southeast-1`) | `500 MB` PostgreSQL DB, `1 GB` File Storage, `5 GB` egress/mo, `50,000` MAU, 7-day idle pause | Lightweight 3-table schema (`< 10 MB` typical), `2 MB` max image upload cap, 6h throttled `/health` DB read prevents pause. |
| **`cron-job.org`** | Free Plan | `10`-minute HTTP GET check (`4,320` checks/mo) | Well within free-tier cron execution limits; targets `/health` only. |
| **GitHub Actions** | Free Tier (Public Repo) | `2,000+` min/mo (`unlimited` on public `pk413/shop-price`) | Single `pr-quality-gate.yml` job running `ruff`, `pytest`, and Chromium Playwright E2E on PRs to `main`. |
| **Raspberry Pi 4 CLI** | Local Hardware | Local CPU/RAM (`Python 3.13.5`, `APP_ENV=development`) | Local dev server (`:8000`), `pytest` unit/API/Playwright E2E runner, and `coderabbit review --plain` gate. |
