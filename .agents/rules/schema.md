---
trigger: model_decision
description: "Apply whenever authoring or reviewing PostgreSQL schemas, migrations, indexes, or Supabase RLS policies."
---

# Supabase PostgreSQL Schema & RLS Rules

- **Row Level Security (RLS)**: Enable RLS (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) on every public table (`categories`, `products`, `purchase_logs`) with explicit least-privilege `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies for `TO authenticated` using **`(select auth.uid()) = user_id`**.
- **Storage Bucket RLS**: Enforce `storage.objects` policies on `bucket_id = 'product-images'` requiring `TO authenticated` and `(select auth.uid())::text = (storage.foldername(name))[1]`. Never permit anonymous writes.
- **Numeric Types**: Use exact `NUMERIC` types for all monetary prices (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) and `quantity_per_bulk` — **never `FLOAT`/`REAL`/`DOUBLE PRECISION` for prices**. `margin_percent` may be float.
- **Keys & Constraints**: Use composite `PRIMARY KEY (purchase_date, id)` on `purchase_logs`, `UNIQUE (user_id, name)` on `categories` and `products`, explicit `CHECK` constraints, and idempotent DDL (`IF NOT EXISTS`, `DROP POLICY IF EXISTS`).
- **Indexes**: Maintain targeted indexes on `(user_id, name)`, `category_id`, `(user_id, product_id, purchase_date DESC, created_at DESC)`, and `(user_id, vendor_name)`.
