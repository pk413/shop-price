# ShopPrice — Product Requirements Document (PRD)

**Version:** 1.0  
**Target Repository:** `pk413/shop-price` (GitHub Project `#2`)  
**Target Domain:** Indian Kirana / Neighborhood Provision Store Retail & Wholesale Price Management  
**Currency & Units:** Indian Rupees (`₹` / INR); Weight/Volume (`kg`, `g`, `L`, `ml`) and Count (`pcs`)

---

## 1. Problem Statement

Neighborhood Kirana store owners in India manage hundreds of daily-use groceries (`Tata Salt`, `Ashirvaad Atta`, `Fortune Sunflower Oil`, `Toor Dal`, `Parle-G`, soaps, sachets) sourced from fluctuating wholesale mandis and distributors. At the shop counter, three operational breakdowns happen every day:

1. **Wholesale Rate Volatility Without History:** When a vendor delivers a 30 kg bag of `Toor Dal` or a 16-pouch carton of `Fortune Sunflower Oil`, the owner often cannot instantly recall the previous purchase cost, making it hard to spot sudden vendor price hikes or drops.
2. **Manual Mental Sub-Unit Math Under Counter Pressure:** Customers regularly ask for `500 g`, `250 g`, or `100 g` (or `500 ml` / `250 ml` / `100 ml`) of loose staples. Mental division on a busy counter leads to calculation errors and awkward fractional paise change.
3. **Unusable Enterprise Software for Elderly Shopkeepers:** Modern SaaS inventory apps assume desktop screens, tiny `12px` tables, low-contrast pastel UIs, and expensive monthly subscriptions. Elderly store owners need a zero-cost, phone-installable counter tool with large `₹` numbers, high contrast, and instant lookup.

**ShopPrice** solves this with a Python-only, installable **Progressive Web App (PWA)** running at **$0/month** on Render Free Tier and Supabase Free Tier, paired with local Raspberry Pi 4 CLI testing.

---

## 2. Target Personas

### 2.1 Primary Persona: Elderly Kirana Store Owner ("Ramesh Ji", Age 64)
- **Context:** Runs a single-counter neighborhood grocery shop from 7:00 AM to 10:00 PM using a budget Android smartphone on shop Wi-Fi or 4G mobile data.
- **Vision & Motor Needs:** Reads with reading glasses under warm tube-light or sunlight glare; requires WCAG AAA (`7:1+`) text contrast, `18px+` labels, `24px+` tabular `₹` figures, and `48px–56px` touch targets to avoid mis-taps.
- **Primary Jobs-to-be-Done:**
  - Open ShopPrice directly from the phone home screen (standalone PWA) and look up `Toor Dal` retail rates (`1 kg`, `500 g`, `250 g`, `100 g`) in under 3 seconds.
  - Log a new wholesale invoice in the evening, adjust either target profit margin (`%`) or desired retail price (`₹`), and immediately see whether the vendor raised or lowered the rate (`▲ Hike`, `▼ Drop`, `● Stable`).

### 2.2 Secondary Persona: Counter Helper / Family Clerk ("Asha", Age 26)
- **Context:** Helps at the counter during peak morning/evening hours and verifies shelf prices on an Android or iOS phone.
- **Primary Jobs-to-be-Done:**
  - Filter products quickly by name or category pill (`Grains & Pulses`, `Cooking Oils`, `Snacks & Biscuits`) without accidentally exposing supplier names or wholesale margins on the counter view.
  - Check cached prices gracefully if mobile data drops temporarily, and export filtered purchase logs as CSV (`shopprice_logs.csv`) for weekly reconciliation.

---

## 3. Scope: MVP vs. Post-MVP

### 3.1 MVP Scope (Committed Baseline)
- **Installable Mobile PWA (`FR-01`):** `manifest.json` with maskable `192x192` and `512x512` icons, `sw.js` cache-first static assets + network-first pages with `/offline` fallback, Android & iOS home-screen installability.
- **Counter Product Lookup (`FR-02`, `FR-03`):** Fast product-name-only search (`q`) and dynamic category pill filtering (`category`) on `/`; automatic `500`/`250`/`100` sub-unit prices rounded **up** to whole rupees (`math.ceil`) for `kg`, `g`, `L`, `ml`; omitted for `pcs`.
- **Multi-Tenant Owner Auth & Security (`FR-04`, `FR-05`):** Email/password Supabase Auth (`/login`, `/register`, `/logout`), `HttpOnly` + `SameSite=Lax` + environment-aware `Secure` cookies, CSRF tokens on forms + `X-CSRF-Token` on HTMX + `Origin`/`Sec-Fetch-Site` checks, 10 req/min/IP auth rate limiting, and Supabase Row Level Security (`(select auth.uid()) = user_id`).
- **Admin Purchase Logger, Categories & Images (`FR-06`, `FR-07`, `FR-08`, `FR-09`):** Category create/delete, bulk purchase logging (`bag`, `box`, `sheets`, `pieces`), bidirectional `margin_percent` (float allowed) ↔ `selling_price_per_unit` (`NUMERIC(12,2)`), optional 2 MB JPEG/PNG/WebP upload validated via magic bytes + Pillow to `product-images` bucket, filterable log table, and CSV export.
- **Price Trend Metrics (`FR-10`):** Date-range and per-product filtering on `/metrics`, deduplicated latest-per-product `hike`/`drop`/`stable` summary counters, and accessible color+icon+text trend badges.
- **HTMX Partial Swaps & Free-Tier Keep-Alive (`FR-11`, `FR-12`):** `HX-Request: true` partial fragment swaps with `Vary: HX-Request`; `GET|HEAD /health` driven by `cron-job.org` every 10 minutes with a 6-hour throttled Supabase `categories` read (zero `APScheduler`).

### 3.2 Out of Scope for MVP (Post-MVP Backlog)
- Barcode / QR scanner integration via WebRTC camera streams.
- Customer billing cart, GST invoicing, UPI QR payment generation, or khata/credit ledger.
- Multi-branch store staff roles or real-time stock quantity decrementing per customer sale.
- WhatsApp/SMS automated price-alert notifications.
- React/Node/SPA rewrites (explicitly banned by project stack rules).

---

## 4. Canonical Functional Requirements (`FR-01` – `FR-12`)

| ID | Capability | Authoritative Requirement & Contract |
|---|---|---|
| `FR-01` | **Installable Mobile PWA** | Serve `/static/manifest.json` (`display: standalone`, `start_url: /`, maskable `192x192` and `512x512` icons) and `/static/sw.js` (versioned cache, cache-first `/static/*`, network-first pages with `/offline` fallback) installable on Android Chrome and iOS Safari. |
| `FR-02` | **Counter Product Lookup & Search** | `GET /` supports product-name search (`q`, `max_length=100`) and active category pill filter (`category`); never searches vendor names or wholesale purchase notes. |
| `FR-03` | **Sub-Unit Weight/Volume Splits** | Weight/volume products (`kg`, `g`, `L`, `ml`, `is_weight_based=true`) display `500`, `250`, and `100` sub-unit prices rounded **up** using `math.ceil` to whole Indian Rupees (`₹`); count-based (`pcs`) items omit sub-units (`{}`). |
| `FR-04` | **Store Owner Authentication** | `GET /login`, `POST /login`, `POST /register`, `POST /logout` backed by Supabase Auth; `HttpOnly`, `SameSite=Lax`, `Secure=(APP_ENV=="production")` session cookie (`Max-Age=3600`); registration enforces `>=8` chars with at least one letter and one digit. |
| `FR-05` | **CSRF & Auth Rate Limiting** | Enforce synchronizer/double-submit CSRF token on HTML forms, `X-CSRF-Token` header on HTMX requests, and `Origin`/`Sec-Fetch-Site` validation (`403` on mismatch); enforce sliding-window IP rate limit (`10 req/min/IP`, `429`) on `/login` and `/register`. |
| `FR-06` | **Category Management** | `POST /admin/categories` and `POST /admin/categories/{cat_id}/delete` scoped by `(select auth.uid()) = user_id` with `UNIQUE (user_id, name)` constraint. |
| `FR-07` | **Bulk Purchase Logger & Pricing** | `POST /admin/log` computes `unit_cost = vendor_bulk_price / quantity_per_bulk` (including `sheets`: `num_sheets * items_per_sheet`), computes bidirectional `margin_percent` (float allowed) ↔ `selling_price_per_unit` (`NUMERIC(12,2)`), and logs composite PK `(purchase_date, id)`. |
| `FR-08` | **Product Image Upload** | Optional `product_image` multipart upload validated by `<= 2 MB` (`2,097,152` bytes), allowed MIME (`image/jpeg`, `image/png`, `image/webp`), magic-byte header + Pillow `Image.verify()`, stored in `product-images` bucket under `{user_id}/{uuid}.{ext}` with storage RLS. |
| `FR-09` | **Filterable Purchase Logs & CSV Export** | `GET /admin` and `GET /admin/export` filter purchase logs by `filter_date`, `filter_product`, and `filter_vendor`; CSV export streams filtered rows as `shopprice_logs.csv`. |
| `FR-10` | **Price Trend & Metrics Tracker** | `GET /metrics` filters by `start_date`, `end_date`, and `product_id`, deduplicates latest trend per product for `hike`/`drop`/`stable` summary counts, and renders color+icon+text trend badges. |
| `FR-11` | **HTMX Partial Swaps** | Requests with `HX-Request: true` return targeted HTML fragments (`#product-grid`, `#logs-table`, `#metrics-results`) with `Vary: HX-Request`; non-HTMX requests return full Jinja2 pages or `303 See Other` PRG redirects. |
| `FR-12` | **Keep-Alive Health Endpoint** | `GET|HEAD /health` returns HTTP `200` for `cron-job.org` (every 10 minutes) and triggers at most 1 throttled Supabase PostgREST read (`categories.select("id").limit(1)`) every 6 hours (`21,600` seconds). |

---

## 5. Non-Functional Requirements (NFRs)

| Category | Requirement | Target / Threshold |
|---|---|---|
| **Accessibility** | WCAG 2.1 Level AAA contrast for elderly vision | `>= 7:1` contrast ratio on all text, prices, and badges; `18px+` body; `24px+` `tabular-nums` prices; `48px–56px` touch targets; color+icon+text trend badges. |
| **Performance** | Counter lookup latency on 4G mobile | `< 200 ms` server response for `GET /` catalog lookup and HTMX `#product-grid` swaps (under typical `< 500` products per shop). |
| **Memory Footprint** | Render Free Tier stability | Stay comfortably below `512 MB` RAM using Python `3.11.11`, single Uvicorn worker (`--workers 1`), zero `APScheduler`, zero Node.js/build tools. |
| **Data Precision** | Monetary calculation accuracy | Exact `NUMERIC(12,2)` / `NUMERIC(12,3)` in PostgreSQL and `Decimal` in Python for all prices/quantities; `margin_percent` allowed as `DOUBLE PRECISION` float; `math.ceil` whole-rupee sub-unit splits. |
| **Security & Isolation** | Multi-tenant tenant isolation | RLS enabled on `categories`, `products`, `purchase_logs`, and `storage.objects` (`(select auth.uid()) = user_id`); `SUPABASE_SERVICE_ROLE_KEY` strictly backend-only; strict CSP (`script-src 'self'`). |
| **Reliability** | Offline & transient network resilience | Service worker `/offline` fallback + cached `/static/*` assets; bounded transient retry helper (`with_retry`) for Supabase calls. |

---

## 6. Free-Tier Constraints & Quotas

| Provider | Free-Tier Quota | ShopPrice Enforcement Strategy |
|---|---|---|
| **Render Web Service** | `512 MB` RAM, `750` instance hours/month, `singapore` region, ephemeral local disk, 15m idle sleep | Run `--workers 1 --proxy-headers --forwarded-allow-ips="*"`, exclude `APScheduler`, store zero files on local disk, keep awake via 10m `cron-job.org` ping (`744 h/mo <= 750 h/mo` for 1 service). |
| **Supabase** | `500 MB` PostgreSQL DB, `1 GB` File Storage, `50,000` MAU, pauses after 7 days inactivity | Normalized 3-table schema, 2 MB image cap, composite indexes, 6h throttled `categories.select("id").limit(1)` inside `/health`. |
| **`cron-job.org`** | Free scheduled HTTP jobs (down to 1-minute intervals) | Single job calling `GET https://shop-price.onrender.com/health` every `10` minutes (`*/10 * * * *`). |
| **GitHub Actions** | Free CI minutes on public repositories (`pk413/shop-price`) | Lightweight `pr-quality-gate.yml` running `ruff`, unit/API `pytest`, and headless Playwright PWA tests on PRs to `main`. |
