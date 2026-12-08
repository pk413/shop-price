# ShopPrice — HTTP, HTMX & Security API Contract

**Runtime:** FastAPI + Uvicorn + Jinja2 + HTMX (`HX-Request`)  
**Environments:**
- Local Raspberry Pi 4 CLI: `http://localhost:8000` (`APP_ENV=development`, `Secure=False` cookies)
- Production Render Free Tier: `https://shop-price.onrender.com` (`APP_ENV=production`, `Secure=True` cookies, `--workers 1 --proxy-headers --forwarded-allow-ips="*"`)

---

## 1. Cross-Cutting Contracts

### 1.1 HTMX Partial-Swap Contract (`FR-11`)
Dynamic read endpoints (`GET /`, `GET /admin`, `GET /metrics`) inspect the `HX-Request` request header:
- **When `HX-Request: true`**: Return HTTP `200` (or `400` on validation error) containing **only** the targeted HTML partial fragment (`#product-grid`, `#logs-table`, `#metrics-results`), and set **`Vary: HX-Request`** so browser/PWA/proxy caches never mix partial fragments with full documents.
- **When `HX-Request` is absent**: Return a complete HTML document extending `base.html`, or `303 See Other` Post/Redirect/Get (PRG) redirects on mutations.

### 1.2 Authentication Cookies (`FR-04`)
| Cookie Name | Contents | `HttpOnly` | `SameSite` | `Secure` | `Max-Age` |
|---|---|---|---|---|---|
| `shopprice_access_token` | Supabase Auth JWT access token | `True` | `lax` | `True` in `production`, `False` in `development` | `3600` (1 hour) |
| `shopprice_csrf` (double-submit) | HMAC-signed or cryptographic random CSRF token | `False` (or form-bound synchronizer token) | `lax` | `True` in `production`, `False` in `development` | `3600` (1 hour) |

- Unauthenticated requests to protected routes (`/admin`, `/admin/*`, `/metrics`) return `303 See Other` redirecting to `/login` (or `HX-Redirect: /login` when `HX-Request: true`).

### 1.3 CSRF & Origin Enforcement (`FR-05`)
All state-changing endpoints (`POST /login`, `POST /register`, `POST /logout`, `POST /admin/categories`, `POST /admin/categories/{cat_id}/delete`, `POST /admin/log`) enforce three layered checks:
1. **`Sec-Fetch-Site` Check**: Reject `Sec-Fetch-Site: cross-site` with HTTP `403`.
2. **`Origin` Netloc Check**: When `Origin` header is present, `urlparse(origin).netloc` must match `request.base_url.netloc`; otherwise return HTTP `403`.
3. **Synchronizer / Double-Submit Token**:
   - Standard HTML `<form method="post">` submissions must include `<input type="hidden" name="csrf_token" value="...">`.
   - HTMX `POST` requests must supply `X-CSRF-Token` (injected globally in `app/static/js/app.js` via `htmx:configRequest`).
   - Verified server-side using `hmac.compare_digest`; missing or mismatched tokens return HTTP `403`.

### 1.4 Security Response Headers
Every HTML and API response includes:
- `Content-Security-Policy`: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' https://*.supabase.co data: blob:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`

---

## 2. Route Summary Matrix

| Method | Path | Auth Required | CSRF Checked | Rate Limited | HTMX Partial Target | Canonical FR |
|---|---|---|---|---|---|---|
| `GET` | `/` | Optional (JWT enables RLS catalog) | No | No | `#product-grid` | `FR-02`, `FR-03`, `FR-11` |
| `GET` | `/login` | No | No | No | — | `FR-04` |
| `POST` | `/login` | No | Yes | Yes (`10/min/IP`) | — | `FR-04`, `FR-05` |
| `POST` | `/register` | No | Yes | Yes (`10/min/IP`) | — | `FR-04`, `FR-05` |
| `POST` | `/logout` | Optional | Yes | No | — | `FR-04`, `FR-05` |
| `GET` | `/admin` | Yes | No | No | `#logs-table` | `FR-06`, `FR-09`, `FR-11` |
| `GET` | `/admin/export` | Yes | No | No | — (`text/csv`) | `FR-09` |
| `POST` | `/admin/categories` | Yes | Yes | No | `#category-manager` / PRG | `FR-06`, `FR-11` |
| `POST` | `/admin/categories/{cat_id}/delete` | Yes | Yes | No | `#category-manager` / PRG | `FR-06`, `FR-11` |
| `POST` | `/admin/log` | Yes | Yes | No | `#logs-table` / PRG | `FR-07`, `FR-08`, `FR-11` |
| `GET` | `/metrics` | Yes | No | No | `#metrics-results` | `FR-10`, `FR-11` |
| `GET`, `HEAD` | `/health` | No | No | No | — (`application/json` / headers) | `FR-12` |
| `GET` | `/offline` | No | No | No | — (`text/html`) | `FR-01` |
| `GET` | `/static/*` | No | No | No | — | `FR-01` |

---

## 3. Detailed Endpoint Contracts

### 3.1 `GET /` — Counter Product Lookup & Search (`FR-02`, `FR-03`, `FR-11`)
Displays retail selling prices in `₹` and `500`/`250`/`100` `math.ceil` sub-unit splits for weight/volume items (`kg`, `g`, `L`, `ml`); omits sub-unit boxes for `pcs`.

- **Query Parameters**:
  - `q` (`str`, optional, `max_length=100`): Case-insensitive substring filter matched **strictly against `products.name`** (never vendor names or purchase notes).
  - `category` (`str`, optional, `max_length=60`): Exact category name filter matching one of the active category pills derived from the catalog.
- **Headers**:
  - Optional `HX-Request: true`
- **Responses**:
  - `200 OK` (`text/html`, `Vary: HX-Request`):
    - Full page (`home.html`) when `HX-Request` is absent.
    - `#product-grid` fragment when `HX-Request: true`.
  - Context fields per product card:
    - `id` (`UUID`), `name` (`str`), `category` (`str`), `image_url` (`str`), `unit_type` (`kg|g|L|ml|pcs`), `selling_price` (formatted `NUMERIC(12,2)` e.g. `"64.90"`), `sub_prices` (`{"500": "33", "250": "17", "100": "7"}` rounded up via `math.ceil` for weight/volume, or `{}` for `pcs`).

---

### 3.2 `GET /login`, `POST /login`, `POST /register`, `POST /logout` (`FR-04`, `FR-05`)

#### `GET /login`
- **Response**: `200 OK` (`text/html`) rendering `auth.html` with CSRF token embedded.

#### `POST /login`
- **Content-Type**: `application/x-www-form-urlencoded`
- **Form Fields**:
  - `email` (`str`, required, trimmed & lowercased, regex `^[^@\s]+@[^@\s]+\.[^@\s]+$`)
  - `password` (`str`, required, non-empty)
  - `csrf_token` (`str`, required unless `X-CSRF-Token` provided)
- **Rate Limit**: Sliding window `10` attempts per `60` seconds per client IP (resolved via `--proxy-headers` on Render).
- **Responses**:
  - `303 See Other` → `Location: /admin`, sets `shopprice_access_token` cookie (`HttpOnly`, `SameSite=Lax`, `Secure=(APP_ENV=="production")`, `Max-Age=3600`).
  - `400 Bad Request`: Invalid email format or blank password.
  - `401 Unauthorized`: Supabase Auth rejects credentials (`Incorrect email or password`).
  - `403 Forbidden`: Cross-site `Origin`/`Sec-Fetch-Site` or invalid/missing CSRF token.
  - `429 Too Many Requests`: Exceeded `10` requests in `60s` window (`Too many attempts. Please wait a minute and try again.`).
  - `503 Service Unavailable`: Supabase client unconfigured.

#### `POST /register`
- **Content-Type**: `application/x-www-form-urlencoded`
- **Form Fields**: `email`, `password` (`>= 8` chars, must contain at least 1 ASCII letter and 1 digit), `csrf_token`.
- **Rate Limit**: Shares the `10 req / 60s / IP` auth sliding window.
- **Responses**:
  - `200 OK`: Account created; renders confirmation banner (`Account created! Please check your email to confirm, then sign in.`).
  - `400 Bad Request`: Invalid email, weak password, or Supabase signup error.
  - `403 Forbidden`: CSRF or cross-site check failed.
  - `429 Too Many Requests`: Rate limit exceeded.
  - `503 Service Unavailable`: Supabase client unconfigured.

#### `POST /logout`
- **Form Fields**: `csrf_token` (or `X-CSRF-Token` header).
- **Responses**:
  - `303 See Other` → `Location: /`, deletes `shopprice_access_token` cookie.
  - `403 Forbidden`: CSRF or cross-site check failed.

---

### 3.3 `GET /admin` — Store Owner Dashboard (`FR-06`, `FR-09`, `FR-11`)
- **Auth**: Requires valid `shopprice_access_token` cookie; otherwise `303` → `/login`.
- **Query Parameters**:
  - `filter_date` (`str`, optional, `YYYY-MM-DD`)
  - `filter_product` (`str`, optional, `max_length=100`, substring match on product name)
  - `filter_vendor` (`str`, optional, `max_length=100`, case-insensitive `ilike` substring on `vendor_name`)
- **Responses**:
  - `200 OK` (`text/html`, `Vary: HX-Request`):
    - Returns `admin.html` with categories, filtered purchase logs (up to 100 most recent ordered by `purchase_date DESC`), and today's ISO date.
    - When `HX-Request: true`, returns `#logs-table` partial fragment only.

---

### 3.4 `GET /admin/export` — Filtered CSV Export (`FR-09`)
- **Auth**: Requires valid `shopprice_access_token` cookie; otherwise `303` → `/login`.
- **Query Parameters**: Same as `GET /admin` (`filter_date`, `filter_product`, `filter_vendor`).
- **Response (`200 OK`)**:
  - `Content-Type: text/csv; charset=utf-8`
  - `Content-Disposition: attachment; filename="shopprice_logs.csv"`
  - Exact CSV Header Row:
    ```csv
    Date,Product,Vendor,Bulk Format,Bulk Price,Qty,Unit Cost,Margin %,Selling Price,Trend
    ```
  - Example Data Row:
    ```csv
    2026-12-08,Sona Masoori Rice,Sri Lakshmi Rice Mill,bag,1375.00,25.000,55.00,18.0,64.90,hike
    ```

---

### 3.5 `POST /admin/categories` & `POST /admin/categories/{cat_id}/delete` (`FR-06`)

#### `POST /admin/categories`
- **Auth & CSRF**: Required.
- **Form Fields**: `name` (`str`, required, trimmed non-empty), `csrf_token`.
- **Behavior**: Inserts `{name, user_id}` using the user's RLS-scoped Supabase client; `UNIQUE (user_id, name)` rejects duplicate category names for the same owner.
- **Responses**:
  - `303 See Other` → `/admin` (or `200 OK` `#category-manager` fragment when `HX-Request: true`).
  - `400 Bad Request`: Duplicate or invalid category name.
  - `403 Forbidden`: Cross-site / CSRF failure.

#### `POST /admin/categories/{cat_id}/delete`
- **Auth & CSRF**: Required.
- **Path Parameter**: `cat_id` (`UUID`).
- **Behavior**: Deletes `categories` row matching `id = cat_id AND user_id = user.id`; linked `products.category_id` becomes `NULL` (`ON DELETE SET NULL`).
- **Responses**: `303 See Other` → `/admin` (or `200 OK` fragment on HTMX), `400` on DB error, `403` on CSRF failure.

---

### 3.6 `POST /admin/log` — Bulk Purchase Logger & Image Upload (`FR-07`, `FR-08`)
- **Content-Type**: `multipart/form-data`
- **Auth & CSRF**: Required (`csrf_token` form field or `X-CSRF-Token` header).
- **Form Fields**:
  - `purchase_date` (`str`, `YYYY-MM-DD`, required)
  - `product_name` (`str`, required, trimmed; reuses existing product by case-insensitive match for `user_id` or creates new product)
  - `category_id` (`UUID`, optional; verified to belong to `user_id`)
  - `image_url` (`str`, optional fallback image URL)
  - `product_image` (`UploadFile`, optional multipart image)
  - `vendor_name` (`str`, required, trimmed non-empty)
  - `bulk_format` (`str`, required: `bag` | `box` | `sheets` | `pieces`)
  - `vendor_bulk_price` (`Decimal`, required, `>= 0`)
  - `quantity_per_bulk` (`Decimal`, required unless `bulk_format == "sheets"`, `> 0`)
  - `num_sheets` (`int > 0`, optional, used when `bulk_format == "sheets"`)
  - `items_per_sheet` (`int > 0`, optional, used when `bulk_format == "sheets"`, computes `qty = num_sheets * items_per_sheet`)
  - `unit_type` (`str`, default `"kg"`: `kg` | `g` | `L` | `ml` | `pcs`; sets `is_weight_based = unit_type in ("kg", "g", "L", "ml")`)
  - `price_mode` (`str`, `"margin"` | `"selling"`, default `"margin"`)
  - `margin_percent` (`float` / `Decimal`, required if `price_mode == "margin"`, `>= -100`)
  - `selling_price_per_unit` (`Decimal`, required if `price_mode == "selling"`, `>= 0`)
- **Image Upload Pipeline (`FR-08`)**:
  1. Size check: `1 <= len(bytes) <= 2,097,152` (2 MB).
  2. MIME check: `image/jpeg`, `image/png`, `image/webp`.
  3. Magic-byte signature check (`\xff\xd8\xff`, `\x89PNG\r\n\x1a\n`, `RIFF....WEBP`).
  4. Pillow decode check: `PIL.Image.open(BytesIO(content)).verify()`.
  5. Upload to private `product-images` bucket at `{user_id}/{uuid4().hex}.{ext}` and resolve signed URL / authorized path.
- **Pricing & Trend Execution**:
  - Computes `unit_cost`, bidirectional `margin_percent` <-> `selling_price_per_unit`, queries most recent prior `purchase_date` `unit_cost_price` for `(user_id, product_id)`, sets `price_trend` (`hike` | `drop` | `stable`), and inserts into `purchase_logs`.
- **Responses**:
  - `303 See Other` → `/admin` (or `200 OK` `#logs-table` fragment when `HX-Request: true`).
  - `400 Bad Request`: Invalid price/quantity, invalid `sheets` dimensions, unknown `category_id`, or rejected `product_image`.
  - `403 Forbidden`: Cross-site / CSRF failure.
  - `500 Internal Server Error`: Supabase persistence failure.

---

### 3.7 `GET /metrics` — Price Trend & History Analytics (`FR-10`, `FR-11`)
- **Auth**: Requires valid `shopprice_access_token` cookie; otherwise `303` → `/login`.
- **Query Parameters**:
  - `start_date` (`str`, optional `YYYY-MM-DD`)
  - `end_date` (`str`, optional `YYYY-MM-DD`)
  - `product_id` (`UUID`, optional)
- **Validation**: Invalid ISO date syntax or `start_date > end_date` returns HTTP `400` with `load_error = True` and helper alert.
- **Aggregation Rules**:
  - Queries `purchase_logs` ordered by `purchase_date DESC, created_at DESC`.
  - Deduplicates by `product_id` using the latest entry per product within the filtered range to compute summary `counts = {"hike": int, "drop": int, "stable": int}`.
  - Caps detailed `history` rows at `200` for mobile rendering speed.
- **Responses**:
  - `200 OK` (`text/html`, `Vary: HX-Request`): Full `metrics.html` page or `#metrics-results` partial fragment when `HX-Request: true`.
  - `400 Bad Request`: Invalid date filter.

---

### 3.8 `GET /health` & `HEAD /health` — Keep-Alive Endpoint (`FR-12`)
- **Purpose**: Invoked every 10 minutes (`*/10 * * * *`) by external **`cron-job.org`** to keep Render Free Tier awake, and by Render's `healthCheckPath: /health`.
- **Throttled Supabase Keep-Alive**:
  - Maintains an in-process monotonic timestamp (`_LAST_SUPABASE_PING_AT`) guarded by a thread lock.
  - At most once every **6 hours** (`21,600` seconds), executes one lightweight read: `client.table("categories").select("id").limit(1).execute()`.
  - `APScheduler` is **not** used in the target runtime to stay well within Render's 512 MB RAM ceiling.
- **Response (`200 OK`)**:
  - `GET /health`:
    ```json
    {
      "status": "ok",
      "app": "ShopPrice",
      "env": "production",
      "supabase_configured": true,
      "supabase_ping_ran": false
    }
    ```
  - `HEAD /health`: HTTP `200 OK` with empty body.

---

### 3.9 `GET /offline` & Static PWA Assets (`FR-01`)
- `GET /offline` → `200 OK` (`text/html`) serving `offline.html` cached by `/static/sw.js`.
- `GET /static/manifest.json` → `200 OK` (`application/manifest+json`) with `display: "standalone"`, `start_url: "/"`, and maskable `192x192` + `512x512` PNG icons.
- `GET /static/sw.js` → `200 OK` (`application/javascript`) with cache-first `/static/*` and network-first page fallback to `/offline`.

---

## 4. Existing-Code vs. Target Spec Alignment Notes

Inspection of the current `app/` codebase identifies the following exact deltas between existing code and this target API specification (tracked as actionable issues in `docs/TASKS.md`):
1. **Keep-Alive (`app/main.py`, `app/services/keepalive.py`, `requirements.txt`)**: Currently imports `APScheduler` and exposes only `@app.get("/health")` without `HEAD /health` or the 6-hour throttled `categories.select("id").limit(1)` read.
2. **Sub-Unit Rounding (`app/services/pricing.py`, `app/routers/home.py`)**: `calculate_sub_prices` currently rounds with `ROUND_HALF_UP` to 2 decimals (`70.00`) instead of `math.ceil` whole rupees (`₹`), and `home.py` formats sub-prices as `.2f`.
3. **HTMX Partial Swaps (`app/routers/{home,admin,metrics}.py`, `app/static/js/`)**: Currently returns full pages unconditionally; needs `HX-Request: true` partial branching with `Vary: HX-Request` and self-hosted `htmx.min.js`.
4. **CSRF Form & Header Tokens (`app/routers/{auth,admin}.py`, `app/templates/`)**: Currently validates `_is_cross_site` (`Origin` / `Sec-Fetch-Site`), but lacks synchronizer/double-submit `csrf_token` hidden inputs and `X-CSRF-Token` verification.
5. **Image Upload Hardening & Private Bucket (`app/services/storage.py`)**: Currently validates size, MIME, and magic bytes, but lacks `PIL.Image.verify()` (`Pillow`) and uses `get_public_url()` on the private `product-images` bucket instead of signed URLs.
6. **RLS JWT Enforcement (`app/routers/{admin,metrics}.py`)**: Currently `metrics.py` calls `get_supabase_client(use_service_role=True)` and `admin.py` falls back to `use_service_role=True` instead of strictly passing the user's `access_token` JWT under RLS.
7. **Security Headers & Config (`app/main.py`, `app/config.py`)**: Missing response security headers middleware (`CSP`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) and `session_secret_key` setting.
8. **Exact NUMERIC Serialization (`app/routers/admin.py`)**: Currently casts `Decimal` values to `float(...)` in the `purchase_logs.insert({...})` JSON payload instead of stringifying `Decimal` values (`str(bulk_price)`) for PostgREST `NUMERIC` parsing.
