# ShopPrice — Authoritative Acceptance Criteria & Verification Gates

Every scenario below is written in testable `Given / When / Then` form and maps 1-to-1 to canonical functional requirements `FR-01` through `FR-12`, security invariants, and Playwright mobile/PWA gates.

---

## 1. Functional Acceptance Criteria (`FR-01` .. `FR-12`)

### `FR-01` — Installable Mobile PWA & Offline Fallback
- **AC-01.1 (Manifest Installability)**:
  - **Given** a browser loads `GET /` on `http://localhost:8000` (RPi 4) or `https://shop-price.onrender.com` (Render),
  - **When** `/static/manifest.json` is fetched,
  - **Then** HTTP `200` returns valid JSON with `"display": "standalone"`, `"start_url": "/"`, `"theme_color": "#143628"`, `"background_color": "#FAF8F5"`, and both `192x192` and `512x512` PNG icons with `"purpose": "any maskable"`.
- **AC-01.2 (Service Worker Registration & Offline Fallback)**:
  - **Given** `/static/sw.js` is active (`navigator.serviceWorker.ready`),
  - **When** network connectivity drops (Playwright `context.set_offline(True)`) and the user requests an uncached page or `/static/css/styles.css`,
  - **Then** `/static/*` assets resolve from cache-first storage and uncached HTML navigations fall back cleanly to `/offline` (`200 OK`) displaying an 18px+ readable retry notice.

### `FR-02` — Counter Product Lookup & Search
- **AC-02.1 (Product-Name-Only Search)**:
  - **Given** a catalog containing `"Sona Masoori Rice"` (bought from vendor `"Sri Lakshmi Rice Mill"`) and `"Toor Dal (Arhar)"` (bought from `"APMC Pulse Traders"`),
  - **When** the clerk submits `GET /?q=Rice`,
  - **Then** `"Sona Masoori Rice"` appears in the grid; **when** the clerk submits `GET /?q=APMC` (a vendor name), `"Toor Dal (Arhar)"` is **not** returned because search strictly matches `products.name`.
- **AC-02.2 (Dynamic Category Pill Filtering)**:
  - **Given** categories `"Grains & Pulses"` and `"Snacks & Biscuits"` have assigned products, while `"Frozen Foods"` has zero products,
  - **When** `GET /` renders,
  - **Then** only `"All"`, `"Grains & Pulses"`, and `"Snacks & Biscuits"` pills render; clicking `"Snacks & Biscuits"` (`GET /?category=Snacks+%26+Biscuits`) shows only snack items.

### `FR-03` — Sub-Unit Weight/Volume Splits (`500`, `250`, `100` via `math.ceil`)
- **AC-03.1 (Weight & Volume `math.ceil` Whole-Rupee Splits for `kg`, `g`, `L`, `ml`)**:
  - **Given** `"Sona Masoori Rice"` has `unit_type = "kg"`, `is_weight_based = True`, and `selling_price_per_unit = ₹64.90` (and volume items like `"Cold-Pressed Sunflower Oil"` in `L` / `"Amul Taaza Milk"` in `ml` also have `is_weight_based = True`),
  - **When** counter cards render on `GET /`,
  - **Then** sub-unit boxes display `500`: `₹33` (`ceil(32.45)`), `250`: `₹17` (`ceil(16.225)`), `100`: `₹7` (`ceil(6.49)`) for Rice, and `500 ml`: `₹83`, `250 ml`: `₹42`, `100 ml`: `₹17` for Sunflower Oil (`₹165.00/L`), using `tabular-nums`.
- **AC-03.2 (Count-Based Item Omission)**:
  - **Given** `"Parle-G Gold Biscuits"` has `unit_type = "pcs"` and `is_weight_based = False`,
  - **When** `calculate_sub_prices(Decimal("10.00"), is_weight_based=False)` runs and `GET /` renders,
  - **Then** it returns `{}` and no `500`/`250`/`100` split boxes are rendered on the card.

### `FR-04` — Store Owner Authentication & Session Cookies
- **AC-04.1 (Login Cookie Attributes)**:
  - **Given** a registered store owner submits valid credentials to `POST /login` with a valid CSRF token,
  - **When** `APP_ENV=production` (Render HTTPS),
  - **Then** the server responds `303 See Other` to `/admin` and sets `shopprice_access_token` with `HttpOnly`, `SameSite=lax`, `Secure`, and `Max-Age=3600`; **when** `APP_ENV=development` (RPi 4 local CLI), `Secure` is `False` so `http://localhost:8000` persists the cookie.
- **AC-04.2 (Password Policy on Registration)**:
  - **Given** an unauthenticated visitor submits `POST /register` with password `"kirana"` (`< 8` chars) or `"12345678"` (no letter),
  - **When** validation executes,
  - **Then** the server rejects with HTTP `400` and never calls `supabase.auth.sign_up`.
- **AC-04.3 (Logout & Protected Route Redirect)**:
  - **Given** an authenticated owner submits `POST /logout`,
  - **When** the response completes,
  - **Then** `shopprice_access_token` is cleared, redirecting `303` to `/`, and subsequent `GET /admin` or `GET /metrics` redirects `303` to `/login`.

### `FR-05` — CSRF Protection & Auth Rate Limiting
- **AC-05.1 (CSRF Rejection)**:
  - **Given** a `POST` request to `/login`, `/admin/categories`, `/admin/log`, or `/logout` has `Sec-Fetch-Site: cross-site`, a mismatched `Origin`, or a missing/invalid `csrf_token` / `X-CSRF-Token`,
  - **When** the endpoint processes the request,
  - **Then** it rejects immediately with HTTP `403` without mutating state.
- **AC-05.2 (Sliding-Window Auth Rate Limit)**:
  - **Given** a single client IP sends `10` requests to `POST /login` or `POST /register` within `60` seconds,
  - **When** the `11th` request arrives within the same `60`-second window,
  - **Then** the server returns HTTP `429 Too Many Requests` without invoking Supabase Auth.

### `FR-06` — Category Management (RLS & Uniqueness)
- **AC-06.1 (Create & Delete Category)**:
  - **Given** an authenticated store owner submits `POST /admin/categories` with `name="Grains & Pulses"`,
  - **When** the insert succeeds under RLS `(select auth.uid()) = user_id`,
  - **Then** `"Grains & Pulses"` appears in the category list; submitting `"Grains & Pulses"` a second time for the same owner triggers `UNIQUE (user_id, name)` and returns HTTP `400`.
- **AC-06.2 (Safe Category Deletion)**:
  - **Given** `"Sona Masoori Rice"` belongs to `"Grains & Pulses"`,
  - **When** the owner executes `POST /admin/categories/{cat_id}/delete`,
  - **Then** the category is deleted and `"Sona Masoori Rice"` remains intact with `category_id = NULL` (`"Uncategorized"` on Home).

### `FR-07` — Bulk Purchase Logger & Bidirectional Pricing
- **AC-07.1 (Margin-Driven Mode with Float Margin)**:
  - **Given** `"Toor Dal (Arhar)"` (`kg`, `bag`) is logged with `vendor_bulk_price = ₹3600.00`, `quantity_per_bulk = 30.000`, `price_mode = "margin"`, and `margin_percent = 12.5`,
  - **When** `POST /admin/log` executes,
  - **Then** `unit_cost_price = ₹120.00`, `selling_price_per_unit = ₹135.00`, and `margin_percent = 12.5` are stored in `purchase_logs`.
- **AC-07.2 (Selling-Price-Driven Mode)**:
  - **Given** `"Cold-Pressed Sunflower Oil"` (`L`, `box`) is logged with `vendor_bulk_price = ₹2100.00`, `quantity_per_bulk = 15.000`, `price_mode = "selling"`, and `selling_price_per_unit = ₹165.00`,
  - **When** `POST /admin/log` executes,
  - **Then** `unit_cost_price = ₹140.00` and `margin_percent` is reverse-computed as `17.86` (from `((165 - 140) / 140) * 100 = 17.8571...`).
- **AC-07.3 (`sheets` Bulk Format Multiplication)**:
  - **Given** `"Clinic Plus Shampoo Sachet"` (`pcs`, `sheets`) is logged with `vendor_bulk_price = ₹144.00`, `num_sheets = 16`, `items_per_sheet = 12`,
  - **When** `POST /admin/log` executes,
  - **Then** `quantity_per_bulk = 192.000` and `unit_cost_price = ₹0.75`.

### `FR-08` — Hardened Product Image Upload (`product-images`)
- **AC-08.1 (Valid Upload)**:
  - **Given** a new product is logged with a `450 KB` valid PNG image (`image/png`, valid `\x89PNG\r\n\x1a\n` header, passes `PIL.Image.verify()`),
  - **When** `POST /admin/log` uploads the image,
  - **Then** it stores the file at `{user_id}/{uuid}.{ext}` in the private `product-images` bucket and associates the resolved image URL with `products.image_url`.
- **AC-08.2 (Rejection of Oversized, Spoofed, or Corrupt Files)**:
  - **Given** an upload is `> 2,097,152` bytes (2 MB), declares `image/svg+xml`, or sends `image/png` MIME with non-PNG bytes or corrupt Pillow payload,
  - **When** validation runs,
  - **Then** the server rejects with HTTP `400` and writes nothing to Supabase Storage.

### `FR-09` — Filterable Purchase Logs & CSV Export
- **AC-09.1 (Filtered Admin Table & CSV Parity)**:
  - **Given** 3 logs exist (`Sona Masoori Rice` on `2026-12-08`, `Toor Dal` on `2026-12-07`, `Parle-G` on `2026-12-06`),
  - **When** the owner requests `GET /admin/export?filter_vendor=APMC`,
  - **Then** HTTP `200` returns `Content-Type: text/csv`, `Content-Disposition: attachment; filename="shopprice_logs.csv"`, header row `Date,Product,Vendor,Bulk Format,Bulk Price,Qty,Unit Cost,Margin %,Selling Price,Trend`, and only the matching `Toor Dal` row.

### `FR-10` — Price Trend & Metrics Analytics
- **AC-10.1 (Latest-Log Deduplication & Trend Counts)**:
  - **Given** `"Sona Masoori Rice"` had a `drop` on `2026-12-01` and a `hike` on `2026-12-08`, while `"Toor Dal"` had a `drop` on `2026-12-07`,
  - **When** `GET /metrics` runs,
  - **Then** summary counts equal `hike = 1`, `drop = 1`, `stable = 0` (counting only the latest entry per `product_id`), and every table row shows both icon and text (`▲ Hike`, `▼ Drop`, `● Stable`).
- **AC-10.2 (Invalid Date Bounds)**:
  - **Given** `GET /metrics?start_date=2026-12-10&end_date=2026-12-01`,
  - **When** validated,
  - **Then** HTTP `400` renders with `"From Date must be on or before To Date."`.

### `FR-11` — HTMX Partial-Swap Contract
- **AC-11.1 (Partial vs Full Document)**:
  - **Given** a clerk types into the Home search input triggering `GET /?q=Rice` with header `HX-Request: true`,
  - **When** FastAPI responds,
  - **Then** the response includes header `Vary: HX-Request` and HTML containing `#product-grid` **without** `<html>`, `<head>`, or bottom navigation; omitting `HX-Request` returns the full page.
  - **And** the same `HX-Request: true` + `Vary: HX-Request` contract holds for `#logs-table` on `/admin` and `#metrics-results` on `/metrics`.

### `FR-12` — Keep-Alive Health Endpoint (`cron-job.org`, No `APScheduler`)
- **AC-12.1 (`GET|HEAD /health` & 6-Hour Supabase Throttle)**:
  - **Given** `APScheduler` is not running in the process,
  - **When** `cron-job.org` sends `GET /health` or `HEAD /health` every 10 minutes,
  - **Then** HTTP `200` is returned immediately; the first probe after startup or `>= 21,600` seconds triggers one lightweight `categories.select("id").limit(1)` query, and subsequent probes within 6 hours skip the DB read while still returning `200`.

---

## 2. Exact Kirana Pricing & Trend Test Vectors (INR `₹`)

All test implementations in `tests/test_pricing.py` must pass these deterministic vectors:

| Vector ID | Scenario / Product | Inputs (`₹` / Unit) | Expected `unit_cost` | Expected `margin_percent` | Expected `selling_price` | Expected `sub_prices` (`math.ceil`) | Expected `price_trend` |
|---|---|---|---|---|---|---|---|
| `PV-01` | Sona Masoori Rice (`kg`, `bag`, margin mode) | `bulk=1375.00`, `qty=25.000`, `margin=18.0`, `prev=52.00` | `55.00` | `18.0` | `64.90` | `{"500": 33, "250": 17, "100": 7}` | `hike` |
| `PV-02` | Toor Dal (`kg`, `bag`, float margin `12.5%`) | `bulk=3600.00`, `qty=30.000`, `margin=12.5`, `prev=128.00` | `120.00` | `12.5` | `135.00` | `{"500": 68, "250": 34, "100": 14}` | `drop` |
| `PV-03` | Sunflower Oil (`L`, `box`, selling mode) | `bulk=2100.00`, `qty=15.000`, `selling=165.00`, `prev=140.00` | `140.00` | `17.86` | `165.00` | `{"500": 83, "250": 42, "100": 17}` | `stable` |
| `PV-04` | Tata Salt (`kg`, `bag`, float margin `19.05%`) | `bulk=525.00`, `qty=25.000`, `margin=19.05`, `prev=None` | `21.00` | `19.05` | `25.00` | `{"500": 13, "250": 7, "100": 3}` | `stable` |
| `PV-05` | Everest Turmeric (`g`, `box`) | `bulk=750.00`, `qty=10.000`, `margin=20.0`, `prev=None` | `75.00` | `20.0` | `90.00` | `{"500": 45, "250": 23, "100": 9}` | `stable` |
| `PV-06` | Amul Taaza Milk (`ml`, `box`) | `bulk=648.00`, `qty=12.000`, `margin=10.0`, `prev=52.00` | `54.00` | `10.0` | `59.40` | `{"500": 30, "250": 15, "100": 6}` | `hike` |
| `PV-07` | Parle-G Gold (`pcs`, `box`) | `bulk=192.00`, `qty=24.000`, `margin=25.0`, `prev=8.00` | `8.00` | `25.0` | `10.00` | `{}` | `stable` |
| `PV-08` | Clinic Plus Sachet (`pcs`, `sheets` `16x12`) | `bulk=144.00`, `qty=192.000`, `margin=33.33`, `prev=0.70` | `0.75` | `33.33` | `1.00` | `{}` | `hike` |
| `PV-09` | Break-even / Zero-cost clearance boundary | `unit_cost=100.00`, `margin=-100.0` | `100.00` | `-100.0` | `0.00` | `{"500": 0, "250": 0, "100": 0}` | — |
| `PV-10` | Invalid boundary inputs | `qty=0`, `bulk=-1`, `margin=-101`, `NaN`, `Infinity` | Raises `ValueError` | Raises `ValueError` | Raises `ValueError` | Raises `ValueError` (`<0`) | Raises `ValueError` |

---

## 3. Security & RLS Verification Cases

| Test ID | Target Control | Verification Assertion |
|---|---|---|
| `SEC-01` | Cross-Tenant RLS (`categories`, `products`, `purchase_logs`) | Owner B querying or mutating Owner A's `product_id` or `category_id` with Owner B's JWT returns 0 rows / RLS rejection; `schema.sql` enforces `(select auth.uid()) = user_id` on all `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated`. |
| `SEC-02` | Storage Bucket RLS (`product-images`) | Object key outside `{auth.uid()}/...` or anonymous write is rejected by `storage.objects` RLS (`bucket_id = 'product-images'`). |
| `SEC-03` | Cookie Security Flags | `shopprice_access_token` always sets `HttpOnly=True`, `SameSite=Lax`, and `Secure=(APP_ENV=="production")`. |
| `SEC-04` | CSRF Form + HTMX + Origin | `POST` missing `csrf_token`/`X-CSRF-Token`, or with `Sec-Fetch-Site: cross-site` / foreign `Origin`, returns HTTP `403`. |
| `SEC-05` | Rate Limiting (`10 req/min/IP`) | 11th `POST /login` or `POST /register` from same IP within 60s returns HTTP `429`. |
| `SEC-06` | Image Upload Polyglot & Size | `> 2 MB`, `image/svg+xml`, fake PNG magic bytes, or valid PNG header with corrupt image body failing `PIL.Image.verify()` raises `ValueError` / HTTP `400`. |
| `SEC-07` | Security Headers & Secret Isolation | Responses include `CSP` (`script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`; `SUPABASE_SERVICE_ROLE_KEY` never appears in templates, JSON, or logs. |

---

## 4. Playwright Mobile E2E, Elderly Kirana UI & PWA Gates

All automated checks under `tests/e2e/` must verify on a mobile viewport (`390x844`, Chromium):
1. **PWA Manifest & Service Worker**:
   - `<link rel="manifest" href="/static/manifest.json">` present on every page.
   - `manifest.json` fetches `200`, declares maskable `192x192` and `512x512` PNG icons, `display: "standalone"`, `start_url: "/"`.
   - `navigator.serviceWorker.ready` resolves and offline navigation renders `/offline` cleanly.
2. **Elderly Kirana Ergonomics**:
   - Body computed `font-size >= 18px`; retail price elements `font-size >= 24px` with `font-variant-numeric: tabular-nums`.
   - Primary buttons, category pills, form inputs, and bottom-nav links measure `>= 48px` height (`48px–56px` target).
   - Text/background color tokens pass WCAG AAA `7:1+` contrast (`#111827`/`#1A1A1A` on `#FAF8F5`/`#FFFFFF`).
   - Trend indicators display icon + text (`▲ Hike`, `▼ Drop`, `● Stable`) — never color alone.
   - Zero horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`) at `390px` width.
3. **End-to-End Critical Journeys**:
   - Search `"Rice"` on Home (HTMX `#product-grid` swap without full reload) and verify `500`/`250`/`100` `math.ceil` prices in `₹`.
   - Search vendor name on Home and confirm 0 false matches.
   - Login → Log bulk purchase (`kg` margin mode and `sheets` count mode) → Verify Metrics counts → Export filtered CSV → Logout.
