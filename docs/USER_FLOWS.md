# ShopPrice — User Flows & Edge Cases (`USER_FLOWS.md`)

All flows enforce Indian Rupees (`₹` / INR), Kirana weight/volume units (`kg`, `g`, `L`, `ml`) and count units (`pcs`), `500`/`250`/`100` `math.ceil` sub-unit rounding, and elderly-friendly `48px–56px` touch targets.

---

## 1. Flow A — Mobile PWA Install (Android / iOS) & Offline Fallback (`FR-01`)

```mermaid
flowchart TD
    A["Open https://shop-price.onrender.com/ in Chrome (Android) or Safari (iOS)"] --> B["base.html loads /static/manifest.json & registers /static/sw.js"]
    B --> C{"sw.js install event"}
    C --> D["Cache /, /offline, /static/css/styles.css, /static/js/app.js, /static/manifest.json"]
    D --> E{"Platform?"}
    E -->|Android Chrome| F["Tap Browser Menu -> Install App (192/512 maskable icon)"]
    E -->|iOS Safari| G["Tap Share -> Add to Home Screen (apple-touch-icon)"]
    F --> H["Launches in display: standalone without browser URL bar"]
    G --> H
    H --> I{"User taps product or navigates while offline?"}
    I -->|/static/* request| J["sw.js returns Cache-First static asset"]
    I -->|HTML page request| K{"Network fetch succeeds?"}
    K -->|Yes| L["Render live page from FastAPI"]
    K -->|No| M["sw.js serves cached page OR falls back to /offline + offline banner"]
```

### Step-by-Step Edge Cases
1. **Stale Service Worker Cache:** On deploy, bumping `CACHE_NAME` (e.g., `shopprice-v2`) causes `activate` in `sw.js` to delete old caches and claim active clients (`self.clients.claim()`).
2. **Offline Banner & Retry:** `app.js` listens to `online`/`offline` events; when `navigator.onLine === false`, `#offline-banner` (`#FEF3C7` background, `#78350F` text, `8.15:1` AAA) appears clearly at the top, and `/offline` offers a `52px` **Retry Connection** action.
3. **Mutations While Offline:** `sw.js` intercepts only `GET` requests (`if (event.request.method !== "GET") return;`), ensuring `POST` forms on `/admin` or `/login` never silently replay stale mutations out of order.

---

## 2. Flow B — Online / Offline Counter Lookup & `ceil` Sub-Unit Splits (`FR-02`, `FR-03`, `FR-11`)

```mermaid
flowchart TD
    A["Store owner opens Home (/) on shop counter phone"] --> B["Types query e.g. 'Toor' in search box OR taps 'Grains & Pulses' pill"]
    B --> C{"HTMX active (HX-Request: true)?"}
    C -->|Yes| D["GET /?q=Toor&category=... returns #product-grid fragment + Vary: HX-Request"]
    C -->|No| E["GET / returns full home.html page"]
    D --> F["Render product card: Toor Dal — ₹143.00 / kg"]
    E --> F
    F --> G{"is_weight_based (kg, g, L, ml)?"}
    G -->|Yes| H["Compute ceil splits: 500 -> ₹72, 250 -> ₹36, 100 -> ₹15"]
    G -->|No pcs| I["Omit sub-unit row e.g. Parle-G Biscuit — ₹10.00 / pcs"]
```

### Concrete Kirana Pricing Examples (`math.ceil` Sub-Unit Splits)
| Product | Category | Base Price | Unit | `is_weight_based` | `500` Split (`ceil(p*0.50)`) | `250` Split (`ceil(p*0.25)`) | `100` Split (`ceil(p*0.10)`) |
|---|---|---|---|---|---|---|---|
| **Toor Dal** | Grains & Pulses | `₹143.00` | `kg` | `true` | `₹72` (`71.50` → `72`) | `₹36` (`35.75` → `36`) | `₹15` (`14.30` → `15`) |
| **Tata Salt** | Staples | `₹28.00` | `kg` | `true` | `₹14` | `₹7` | `₹3` (`2.80` → `3`) |
| **Ashirvaad Atta** | Flours | `₹62.00` | `kg` | `true` | `₹31` | `₹16` (`15.50` → `16`) | `₹7` (`6.20` → `7`) |
| **Fortune Sunflower Oil** | Cooking Oils | `₹155.00` | `L` | `true` | `₹78` (`77.50` → `78`) | `₹39` (`38.75` → `39`) | `₹16` (`15.50` → `16`) |
| **Parle-G Biscuit** | Snacks | `₹10.00` | `pcs` | `false` | *(omitted)* | *(omitted)* | *(omitted)* |

### Edge Cases
- **Vendor Privacy on Counter Screen:** Searching `Sri Balaji` (a wholesaler name) on `GET /` MUST return zero matches because `q` filters strictly on `products.name` (`FR-02`).
- **Offline Counter Lookup:** If mobile data disconnects mid-shift, `sw.js` returns the most recently cached `/` catalog HTML so Ramesh Ji can still read counter prices.
- **Zero / Missing Price:** A newly created product with no purchase log yet displays `₹0.00` (`500: ₹0`, `250: ₹0`, `100: ₹0`) without division errors.

---

## 3. Flow C — Wholesale Purchase Logging, Bidirectional Margin & Image Upload (`FR-06`, `FR-07`, `FR-08`)

```mermaid
flowchart TD
    A["Owner visits /admin (validates HttpOnly session cookie)"] -->|Unauthenticated| B["303 Redirect to /login"]
    A -->|Authenticated| C["Fill Date, Product, Category, Unit, Vendor, Packaging Format"]
    C --> D{"bulk_format == 'sheets'?"}
    D -->|Yes| E["qty = num_sheets * items_per_sheet (e.g. 2 * 24 = 48 pcs)"]
    D -->|No bag/box/pieces| F["qty = quantity_per_bulk (e.g. 30 kg)"]
    E --> G["Live JS + Backend Decimal: unit_cost = vendor_bulk_price / qty"]
    F --> G
    G --> H{"Owner edits Margin % OR Selling Price ₹?"}
    H -->|Margin %| I["price_mode='margin': selling = unit_cost * (1 + margin/100)"]
    H -->|Selling Price| J["price_mode='selling': margin = ((selling - unit_cost) / unit_cost) * 100"]
    I --> K{"Optional product_image attached?"}
    J --> K
    K -->|Yes| L["Validate <=2MB, MIME, magic bytes, Pillow verify -> upload {user_id}/{uuid}.{ext}"]
    K -->|No| M["Keep existing product image_url or null"]
    L --> N["Compare unit_cost vs prior purchase_date unit_cost_price -> hike/drop/stable"]
    M --> N
    N --> O["Insert purchase_logs (PK: purchase_date, id) -> 303 /admin or HTMX #logs-table"]
```

### Edge Cases
- **CSRF & Origin Guard (`FR-05`):** Any `POST /admin/log` or `POST /admin/categories` missing a valid `csrf_token` / `X-CSRF-Token` or carrying `Sec-Fetch-Site: cross-site` is rejected with HTTP `403`.
- **Invalid Packaging / Zero Quantity:** `quantity_per_bulk <= 0`, negative `vendor_bulk_price`, `margin_percent < -100`, or missing `items_per_sheet` for `sheets` returns HTTP `400` with an accessible error banner (`#7F1D1D` on `#FEF2F2`).
- **Spoofed Image Upload:** Renaming an `.svg` or `.html` payload to `.jpg` fails both magic-byte inspection and Pillow `Image.verify()`, returning HTTP `400` without touching Supabase Storage.
- **Same-Day Multiple Deliveries:** Logging two deliveries of `Toor Dal` on `2026-12-08` from two different mandis succeeds cleanly thanks to composite primary key `(purchase_date, id)`.

---

## 4. Flow D — Price Trend Metrics & CSV Export (`FR-09`, `FR-10`)

```mermaid
flowchart TD
    A["Owner opens /metrics or /admin"] --> B{"Action?"}
    B -->|View Trends| C["GET /metrics?start_date=...&end_date=...&product_id=..."]
    C --> D{"start_date <= end_date?"}
    D -->|No| E["Return HTTP 400 with clear date-range error message"]
    D -->|Yes| F["Query purchase_logs ordered by purchase_date DESC, created_at DESC"]
    F --> G["Deduplicate first seen log per product_id -> increment hike / drop / stable counts"]
    G --> H["Render Summary Cards + History Table (color + icon + text badges)"]
    B -->|Export CSV| I["GET /admin/export?filter_date=...&filter_product=...&filter_vendor=..."]
    I --> J["Stream filtered CSV attachment shopprice_logs.csv (HTTP 200, text/csv)"]
```

### Edge Cases
- **Multi-Purchase Deduplication on `/metrics`:** If `Fortune Sunflower Oil` had a `drop` on `2026-12-01` and a `hike` on `2026-12-08`, the summary counter counts **only** the latest entry (`hike` = +1) so summary cards always reflect unique product counts rather than inflating totals.
- **Empty Filter Results:** If a date range or vendor filter matches zero logs, `/metrics` renders zeroed summary counts (`0 / 0 / 0`) and an explicit empty-state row, while `/admin/export` still returns a valid header-only `shopprice_logs.csv`.
- **Unauthenticated Access:** Direct navigation to `/metrics` or `/admin/export` without a valid session cookie returns `303 See Other` to `/login`.
