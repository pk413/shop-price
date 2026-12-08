# ShopPrice — Database Schema & Row Level Security Specification

**Database Engine:** PostgreSQL 15+ (Supabase Free Tier, Singapore `ap-southeast-1`)  
**Authoritative DDL:** `/schema.sql` (idempotent root schema)  
**Historical Migration:** `/supabase/migrations/001_initial_schema.sql` (preserved for existing test compatibility; alignment tracked in `docs/TASKS.md`)

---

## 1. Design Principles & Data Type Standards

1. **Exact Monetary Precision (`NUMERIC`)**:
   - All monetary prices (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) and physical bulk quantities (`quantity_per_bulk`) strictly use exact PostgreSQL `NUMERIC(12, 2)` and `NUMERIC(12, 3)` types.
   - `FLOAT`, `REAL`, and `DOUBLE PRECISION` are **forbidden** for monetary price columns to eliminate binary floating-point rounding drift in Indian Rupee (`₹` / INR) ledger calculations.
2. **Float Margin Support (`DOUBLE PRECISION`)**:
   - `margin_percent` uses `DOUBLE PRECISION NOT NULL CHECK (margin_percent >= -100)` in `schema.sql`, allowing fractional percentage inputs (such as `12.5%` or reverse-computed margins like `17.8571%`) without overflowing fixed scale while preventing invalid sub-cost margins below `-100%`.
3. **Composite Primary Key on `purchase_logs`**:
   - `PRIMARY KEY (purchase_date, id)` supports multiple wholesale purchases for the same or different products on the same calendar date while guaranteeing row-level uniqueness and natural chronological clustering.
4. **Least-Privilege Multi-Tenant Isolation (RLS)**:
   - Every table in `public` (`categories`, `products`, `purchase_logs`) and `storage.objects` (`product-images` bucket) enables Row Level Security with explicit `SELECT`, `INSERT`, `UPDATE`, and `DELETE` policies scoped `TO authenticated` using `(select auth.uid()) = user_id` (`initPlan` caching per Supabase Postgres Best Practices).
5. **No `SECURITY DEFINER` Exposure**:
   - Zero `SECURITY DEFINER` functions exist in `public`. User-scoped queries authenticate with the user's Supabase JWT so PostgreSQL enforces tenant isolation natively.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    AUTH_USERS ||--o{ CATEGORIES : owns
    AUTH_USERS ||--o{ PRODUCTS : owns
    AUTH_USERS ||--o{ PURCHASE_LOGS : owns
    AUTH_USERS ||--o{ STORAGE_OBJECTS : uploads
    CATEGORIES ||--o{ PRODUCTS : categorizes
    PRODUCTS ||--o{ PURCHASE_LOGS : records

    CATEGORIES {
        uuid id PK "gen_random_uuid()"
        text name UK "UNIQUE(user_id, name)"
        uuid user_id FK "auth.uid()"
        timestamptz created_at "now()"
    }

    PRODUCTS {
        uuid id PK "gen_random_uuid()"
        text name UK "UNIQUE(user_id, name)"
        uuid category_id FK "ON DELETE SET NULL"
        text image_url "nullable"
        text unit_type "kg | g | L | ml | pcs"
        boolean is_weight_based "true for kg/g/L/ml"
        uuid user_id FK "auth.uid()"
        timestamptz created_at "now()"
        timestamptz updated_at "now()"
    }

    PURCHASE_LOGS {
        date purchase_date PK "Composite PK part 1"
        uuid id PK "Composite PK part 2"
        uuid product_id FK "ON DELETE CASCADE"
        text vendor_name "non-blank"
        text bulk_format "bag | box | sheets | pieces"
        numeric_12_2 vendor_bulk_price "CHECK >= 0"
        numeric_12_3 quantity_per_bulk "CHECK > 0"
        numeric_12_2 unit_cost_price "CHECK >= 0"
        double_precision margin_percent "CHECK >= -100"
        numeric_12_2 selling_price_per_unit "CHECK >= 0"
        numeric_12_2 previous_unit_price "nullable, >= 0"
        text price_trend "hike | drop | stable"
        uuid user_id FK "auth.uid()"
        timestamptz created_at "now()"
    }

    STORAGE_OBJECTS {
        uuid id PK
        text bucket_id "product-images (2MB limit)"
        text name "{user_id}/{uuid}.{ext}"
        uuid owner
    }
```

---

## 3. Table & Storage Bucket Definitions

### 3.1 Extension
```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```
Provides `gen_random_uuid()` for UUID primary key defaults.

### 3.2 `public.categories`

| Column | PostgreSQL Type | Nullable | Default | Constraints & Notes |
|---|---|---|---|---|
| `id` | `UUID` | `NOT NULL` | `gen_random_uuid()` | `PRIMARY KEY` |
| `name` | `TEXT` | `NOT NULL` | — | `CHECK (char_length(trim(name)) > 0)` |
| `user_id` | `UUID` | `NOT NULL` | `auth.uid()` | Owner UUID; part of `UNIQUE (user_id, name)` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Timezone-aware UTC creation timestamp |

- **Unique Constraint**: `UNIQUE (user_id, name)` prevents duplicate category names per store owner while permitting different owners to share names like `"Grains & Pulses"`.

### 3.3 `public.products`

| Column | PostgreSQL Type | Nullable | Default | Constraints & Notes |
|---|---|---|---|---|
| `id` | `UUID` | `NOT NULL` | `gen_random_uuid()` | `PRIMARY KEY` |
| `name` | `TEXT` | `NOT NULL` | — | `CHECK (char_length(trim(name)) > 0)` |
| `category_id` | `UUID` | `NULL` | — | `REFERENCES public.categories(id) ON DELETE SET NULL` |
| `image_url` | `TEXT` | `NULL` | — | Optional image path/URL (`product-images` object key or signed/external URL) |
| `unit_type` | `TEXT` | `NOT NULL` | `'kg'` | `CHECK (unit_type IN ('kg', 'g', 'L', 'ml', 'pcs'))` |
| `is_weight_based` | `BOOLEAN` | `NOT NULL` | `true` | `true` for `kg`/`g`/`L`/`ml` (renders `500`/`250`/`100` `math.ceil` splits); `false` for `pcs` |
| `user_id` | `UUID` | `NOT NULL` | `auth.uid()` | Owner UUID; part of `UNIQUE (user_id, name)` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Last update timestamp |

- **Deletion Semantics**: Deleting a category sets `products.category_id = NULL` (`ON DELETE SET NULL`) so counter price cards are preserved under `"Uncategorized"` rather than lost.

### 3.4 `public.purchase_logs`

| Column | PostgreSQL Type | Nullable | Default | Constraints & Notes |
|---|---|---|---|---|
| `purchase_date` | `DATE` | `NOT NULL` | — | **Composite PK part 1** |
| `id` | `UUID` | `NOT NULL` | `gen_random_uuid()` | **Composite PK part 2** |
| `product_id` | `UUID` | `NOT NULL` | — | `REFERENCES public.products(id) ON DELETE CASCADE` |
| `vendor_name` | `TEXT` | `NOT NULL` | — | `CHECK (char_length(trim(vendor_name)) > 0)` |
| `bulk_format` | `TEXT` | `NOT NULL` | — | `CHECK (bulk_format IN ('bag', 'box', 'sheets', 'pieces'))` |
| `vendor_bulk_price` | `NUMERIC(12, 2)` | `NOT NULL` | — | `CHECK (vendor_bulk_price >= 0)` — total wholesale invoice price in `₹` |
| `quantity_per_bulk` | `NUMERIC(12, 3)` | `NOT NULL` | — | `CHECK (quantity_per_bulk > 0)` — units per bulk (supports `0.500` kg or integer sheets total) |
| `unit_cost_price` | `NUMERIC(12, 2)` | `NOT NULL` | — | `CHECK (unit_cost_price >= 0)` — `vendor_bulk_price / quantity_per_bulk` in `₹` |
| `margin_percent` | `DOUBLE PRECISION` | `NOT NULL` | — | `CHECK (margin_percent >= -100)` — float margin percentage |
| `selling_price_per_unit` | `NUMERIC(12, 2)` | `NOT NULL` | — | `CHECK (selling_price_per_unit >= 0)` — counter retail price per base unit in `₹` |
| `previous_unit_price` | `NUMERIC(12, 2)` | `NULL` | — | `CHECK (previous_unit_price IS NULL OR previous_unit_price >= 0)` |
| `price_trend` | `TEXT` | `NOT NULL` | `'stable'` | `CHECK (price_trend IN ('hike', 'drop', 'stable'))` |
| `user_id` | `UUID` | `NOT NULL` | `auth.uid()` | Store owner UUID |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL` | `now()` | Timestamp used for deterministic intra-day ordering |

#### Rationale for Composite Primary Key `(purchase_date, id)`
1. **Multi-Purchase Same-Day Support**: A Kirana owner frequently buys from two different wholesalers on the same day (e.g., morning APMC mandi bag and afternoon distributor top-up). Putting `purchase_date` alone as PK would fail; pairing `(purchase_date, id)` guarantees uniqueness for every invoice entry.
2. **Chronological Clustering & Index Alignment**: Leading the PK B-tree with `purchase_date` keeps date-bounded metrics and audit queries (`WHERE purchase_date BETWEEN ...`) contiguous in index leaf pages.
3. **Partitioning Readiness**: PostgreSQL range partitioning on `purchase_date` requires the partition key to be part of every primary key / unique index. Defining `PRIMARY KEY (purchase_date, id)` upfront allows zero-breaking future yearly/monthly partitioning if logs grow large.

### 3.5 Supabase Storage Bucket (`product-images`)

Configured idempotently in `schema.sql`:
- **Bucket ID & Name**: `'product-images'`
- **Public Access**: `false` (private bucket; read via authenticated session or backend-generated signed URLs)
- **File Size Limit**: `2097152` bytes (`2 MB`)
- **Allowed MIME Types**: `ARRAY['image/jpeg', 'image/png', 'image/webp']`
- **Object Path Convention**: `{user_id}/{uuid}.{ext}` (prevents path traversal, filename collisions, and cross-tenant object overwrites)

---

## 4. Row Level Security (RLS) Policy Matrix

All tables have `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;`. Policies follow `supabase-postgres-best-practices` (`security-rls-performance.md`):
- Separate explicit policies per command (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) instead of coarse `FOR ALL`.
- Scoped strictly `TO authenticated` (never `public` or `anon` write access).
- Wrapped in **`(select auth.uid())`** so PostgreSQL evaluates `auth.uid()` once per statement as an `InitPlan` rather than once per scanned row.
- Both `USING` and `WITH CHECK` on `UPDATE` to block `user_id` reassignment.

| Target | Policy Name | Operation | Role | Predicate (`USING` / `WITH CHECK`) |
|---|---|---|---|---|
| `public.categories` | `categories_select_own` | `SELECT` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `public.categories` | `categories_insert_own` | `INSERT` | `authenticated` | `WITH CHECK ((select auth.uid()) = user_id)` |
| `public.categories` | `categories_update_own` | `UPDATE` | `authenticated` | `USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id)` |
| `public.categories` | `categories_delete_own` | `DELETE` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `public.products` | `products_select_own` | `SELECT` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `public.products` | `products_insert_own` | `INSERT` | `authenticated` | `WITH CHECK ((select auth.uid()) = user_id)` |
| `public.products` | `products_update_own` | `UPDATE` | `authenticated` | `USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id)` |
| `public.products` | `products_delete_own` | `DELETE` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `public.purchase_logs` | `purchase_logs_select_own` | `SELECT` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `public.purchase_logs` | `purchase_logs_insert_own` | `INSERT` | `authenticated` | `WITH CHECK ((select auth.uid()) = user_id)` |
| `public.purchase_logs` | `purchase_logs_update_own` | `UPDATE` | `authenticated` | `USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id)` |
| `public.purchase_logs` | `purchase_logs_delete_own` | `DELETE` | `authenticated` | `USING ((select auth.uid()) = user_id)` |
| `storage.objects` | `product_images_select_own` | `SELECT` | `authenticated` | `USING (bucket_id = 'product-images' AND (select auth.uid())::text = (storage.foldername(name))[1])` |
| `storage.objects` | `product_images_insert_own` | `INSERT` | `authenticated` | `WITH CHECK (bucket_id = 'product-images' AND (select auth.uid())::text = (storage.foldername(name))[1])` |
| `storage.objects` | `product_images_update_own` | `UPDATE` | `authenticated` | `USING (bucket_id = 'product-images' AND (select auth.uid())::text = (storage.foldername(name))[1]) WITH CHECK (...)` |
| `storage.objects` | `product_images_delete_own` | `DELETE` | `authenticated` | `USING (bucket_id = 'product-images' AND (select auth.uid())::text = (storage.foldername(name))[1])` |

---

## 5. Index Design & `EXPLAIN` Query Plans

### 5.1 Index Inventory

| Index Name | Table | Definition | Primary Access Pattern |
|---|---|---|---|
| `idx_categories_user_name` | `public.categories` | `(user_id, name)` | `ORDER BY name` category pills & Admin category dropdown under RLS |
| `idx_products_user_name` | `public.products` | `(user_id, name)` | Home counter product lookup sorted by `name` + `UNIQUE(user_id, name)` enforcement |
| `idx_products_category_id` | `public.products` | `(category_id)` | Foreign-key index preventing sequential scans on category `ON DELETE SET NULL` |
| `idx_purchase_logs_user_product_date` | `public.purchase_logs` | `(user_id, product_id, purchase_date DESC, created_at DESC)` | Latest selling price per product, prior `unit_cost_price` lookup, and Metrics history |
| `idx_purchase_logs_user_vendor` | `public.purchase_logs` | `(user_id, vendor_name)` | Admin purchase log filtering by wholesaler (`filter_vendor`) |

### 5.2 Representative `EXPLAIN` Query Plans

#### Query A: Prior Purchase Cost Lookup (`POST /admin/log` Trend Detection)
```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT unit_cost_price
FROM public.purchase_logs
WHERE user_id = (select auth.uid())
  AND product_id = '3d8b1a20-4c9e-4f1e-9a22-7c4d0e8f1101'
ORDER BY purchase_date DESC, created_at DESC
LIMIT 1;
```
Expected Planner Output:
```text
Limit  (cost=0.28..4.30 rows=1 width=8)
  InitPlan 1 (returns $0)
    ->  Result  (cost=0.00..0.01 rows=1 width=16)
  ->  Index Scan using idx_purchase_logs_user_product_date on purchase_logs
        Index Cond: ((user_id = $0) AND (product_id = '3d8b1a20-4c9e-4f1e-9a22-7c4d0e8f1101'::uuid))
```
Because `idx_purchase_logs_user_product_date` places equality keys `(user_id, product_id)` first and descending sort keys `(purchase_date DESC, created_at DESC)` last, PostgreSQL satisfies `ORDER BY ... LIMIT 1` in a single B-tree index probe with zero sort node (`O(log N)`).

#### Query B: Counter Catalog Ordered by Product Name (`GET /`)
```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id, name, category_id, image_url, unit_type, is_weight_based
FROM public.products
WHERE user_id = (select auth.uid())
ORDER BY name ASC;
```
Expected Planner Output:
```text
Index Scan using idx_products_user_name on products
  InitPlan 1 (returns $0)
    ->  Result  (cost=0.00..0.01 rows=1 width=16)
  Index Cond: (user_id = $0)
```
Pre-ordered `(user_id, name)` avoids an in-memory `Sort` step on Render's 512 MB RAM tier.

#### Query C: Metrics Date Range & Product History (`GET /metrics`)
```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT purchase_date, created_at, product_id, vendor_name,
       unit_cost_price, previous_unit_price, selling_price_per_unit, price_trend
FROM public.purchase_logs
WHERE user_id = (select auth.uid())
  AND product_id = '3d8b1a20-4c9e-4f1e-9a22-7c4d0e8f1101'
  AND purchase_date >= DATE '2026-11-01'
  AND purchase_date <= DATE '2026-12-08'
ORDER BY purchase_date DESC, created_at DESC;
```
Expected Planner Output:
```text
Index Scan using idx_purchase_logs_user_product_date on purchase_logs
  InitPlan 1 (returns $0)
    ->  Result  (cost=0.00..0.01 rows=1 width=16)
  Index Cond: ((user_id = $0)
           AND (product_id = '3d8b1a20-4c9e-4f1e-9a22-7c4d0e8f1101'::uuid)
           AND (purchase_date >= '2026-11-01'::date)
           AND (purchase_date <= '2026-12-08'::date))
```

---

## 6. Realistic Indian Kirana Store Mock Data Specification (INR `₹`)

Use the following canonical fixture dataset across unit tests (`tests/fixtures/`), Playwright E2E seeds, and documentation examples:

### 6.1 Categories
| Name | Owner (`user_id`) |
|---|---|
| `Grains & Pulses` | `owner-001` (`11111111-1111-4111-8111-111111111111`) |
| `Cooking Oils & Ghee` | `owner-001` |
| `Spices & Masala` | `owner-001` |
| `Snacks & Biscuits` | `owner-001` |
| `Personal Care` | `owner-001` |

### 6.2 Products & Pricing Ledger Vectors
All sub-unit splits (`500`, `250`, `100`) apply `math.ceil` rounding to whole rupees (`₹`) for weight/volume units (`kg`, `g`, `L`, `ml`), and return `{}` for `pcs`:

| Product | Category | `unit_type` | `is_weight_based` | `bulk_format` | Vendor | Bulk Price (`₹`) | Qty | Unit Cost (`₹`) | Margin (%) | Selling Price (`₹`) | `500` / `250` / `100` (`₹`) | Prev Cost (`₹`) | Trend |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Sona Masoori Rice` | `Grains & Pulses` | `kg` | `true` | `bag` | `Sri Lakshmi Rice Mill` | `1375.00` | `25.000` | `55.00` | `18.0` | `64.90` | `33` / `17` / `7` | `52.00` | `hike` |
| `Toor Dal (Arhar)` | `Grains & Pulses` | `kg` | `true` | `bag` | `APMC Pulse Traders` | `3600.00` | `30.000` | `120.00` | `12.5` | `135.00` | `68` / `34` / `14` | `128.00` | `drop` |
| `Cold-Pressed Sunflower Oil` | `Cooking Oils & Ghee` | `L` | `true` | `box` | `Kaveri Oil Depot` | `2100.00` | `15.000` | `140.00` | `17.8571` | `165.00` | `83` / `42` / `17` | `140.00` | `stable` |
| `Everest Turmeric Powder` | `Spices & Masala` | `g` | `true` | `box` | `Mahaveer Masala Agency` | `750.00` | `10.000` | `75.00` | `20.0` | `90.00` | `45` / `23` / `9` | `NULL` | `stable` |
| `Amul Taaza Milk (Bulk)` | `Cooking Oils & Ghee` | `ml` | `true` | `box` | `Anand Dairy Hub` | `648.00` | `12.000` | `54.00` | `10.0` | `59.40` | `30` / `15` / `6` | `52.00` | `hike` |
| `Parle-G Gold Biscuits` | `Snacks & Biscuits` | `pcs` | `false` | `box` | `Metro FMCG Distributors` | `192.00` | `24.000` | `8.00` | `25.0` | `10.00` | `—` (`{}`) | `8.00` | `stable` |
| `Clinic Plus Shampoo Sachet` | `Personal Care` | `pcs` | `false` | `sheets` (`16x12`) | `HUL Wholesale Stockist` | `144.00` | `192.000` | `0.75` | `33.33` | `1.00` | `—` (`{}`) | `0.70` | `hike` |

---

## 7. Schema Migration Alignment Note (`001_initial_schema.sql` vs `schema.sql`)

The legacy migration `supabase/migrations/001_initial_schema.sql` differs from authoritative `schema.sql` in five areas that must be reconciled via an additive migration (tracked in `docs/TASKS.md`):
1. `products`: add `UNIQUE (user_id, name)` and `CHECK (unit_type IN ('kg', 'g', 'L', 'ml', 'pcs'))` plus `idx_products_category_id`.
2. `purchase_logs`: `margin_percent` updated from `NUMERIC(8, 2)` to `DOUBLE PRECISION CHECK (margin_percent >= -100)` (float margin support) and non-negative check on `previous_unit_price`.
3. `categories`: add `idx_categories_user_name`.
4. `RLS policies`: migrate coarse `FOR ALL USING (auth.uid() = user_id)` to explicit `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id`.
5. `Storage`: add idempotent `product-images` bucket (`2097152` bytes, `image/jpeg`, `image/png`, `image/webp`) and `storage.objects` RLS policies.
