-- ShopPrice Migration 002: Align Schema, Numeric Checks, Indexes, RLS & Storage Bucket
-- Aligns 001_initial_schema.sql with authoritative root schema.sql.
-- Idempotent PostgreSQL 15+ / Supabase DDL: safe to run on a 001 database, an already-aligned
-- schema.sql database, or repeatedly on re-runs.
--
-- Operator Precondition (No Destructive Data Cleanup):
--   All added CHECK and UNIQUE constraints are validated immediately when applied.
--   If a live 001 database contains pre-existing violating rows (e.g., blank categories.name,
--   products.name, or purchase_logs.vendor_name; invalid products.unit_type; duplicate
--   products(user_id, name); purchase_logs.margin_percent < -100; or negative
--   purchase_logs.previous_unit_price), the ADD CONSTRAINT statement will fail and cleanly
--   roll back the migration transaction. Remediate invalid rows before re-running.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================================
-- 1. Categories: CHECK constraint, index, and least-privilege RLS
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.categories'::regclass
          AND (
              c.conname = 'categories_name_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK\s*\(\s*\(*char_length\s*\(\s*b?trim\s*\(\s*"?name"?\s*(?:::\s*text\s*)?\)\s*\)\s*>\s*0\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.categories
            ADD CONSTRAINT categories_name_check CHECK (char_length(trim(name)) > 0);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_categories_user_name
    ON public.categories (user_id, name);

ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users manage own categories" ON public.categories;
DROP POLICY IF EXISTS "categories_select_own" ON public.categories;
DROP POLICY IF EXISTS "categories_insert_own" ON public.categories;
DROP POLICY IF EXISTS "categories_update_own" ON public.categories;
DROP POLICY IF EXISTS "categories_delete_own" ON public.categories;

CREATE POLICY "categories_select_own"
    ON public.categories
    FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "categories_insert_own"
    ON public.categories
    FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "categories_update_own"
    ON public.categories
    FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "categories_delete_own"
    ON public.categories
    FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ============================================================================
-- 2. Products: CHECK/UNIQUE constraints, indexes, and least-privilege RLS
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.products'::regclass
          AND (
              c.conname = 'products_name_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK\s*\(\s*\(*char_length\s*\(\s*b?trim\s*\(\s*"?name"?\s*(?:::\s*text\s*)?\)\s*\)\s*>\s*0\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.products
            ADD CONSTRAINT products_name_check CHECK (char_length(trim(name)) > 0);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.products'::regclass
          AND (
              c.conname = 'products_unit_type_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~ '^CHECK\s*\(\s*\(*"?unit_type"?\s*(?:=\s*ANY\s*\(\s*\(*ARRAY\[\s*''kg''(?:::\s*(?:text|character varying))?\s*,\s*''g''(?:::\s*(?:text|character varying))?\s*,\s*''L''(?:::\s*(?:text|character varying))?\s*,\s*''ml''(?:::\s*(?:text|character varying))?\s*,\s*''pcs''(?:::\s*(?:text|character varying))?\s*\]\)*(?:\s*::\s*(?:text|character varying)\[\])?\s*\)|IN\s*\(\s*''kg''(?:::\s*(?:text|character varying))?\s*,\s*''g''(?:::\s*(?:text|character varying))?\s*,\s*''L''(?:::\s*(?:text|character varying))?\s*,\s*''ml''(?:::\s*(?:text|character varying))?\s*,\s*''pcs''(?:::\s*(?:text|character varying))?\s*\))\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.products
            ADD CONSTRAINT products_unit_type_check CHECK (unit_type IN ('kg', 'g', 'L', 'ml', 'pcs'));
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.products'::regclass
          AND (
              c.conname = 'products_user_id_name_key'
              OR (
                  c.contype = 'u'
                  AND (
                      pg_catalog.pg_get_constraintdef(c.oid) ~* '^UNIQUE\s*\(\s*"?user_id"?\s*,\s*"?name"?\s*\)$'
                      OR (
                          SELECT array_agg(a.attname::text ORDER BY k.ord)
                          FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord)
                          JOIN pg_catalog.pg_attribute AS a
                            ON a.attrelid = c.conrelid
                           AND a.attnum = k.attnum
                           AND NOT a.attisdropped
                      ) = ARRAY['user_id', 'name']
                  )
              )
          )
    ) THEN
        ALTER TABLE public.products
            ADD CONSTRAINT products_user_id_name_key UNIQUE (user_id, name);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_products_user_name
    ON public.products (user_id, name);

CREATE INDEX IF NOT EXISTS idx_products_category_id
    ON public.products (category_id);

ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users manage own products" ON public.products;
DROP POLICY IF EXISTS "products_select_own" ON public.products;
DROP POLICY IF EXISTS "products_insert_own" ON public.products;
DROP POLICY IF EXISTS "products_update_own" ON public.products;
DROP POLICY IF EXISTS "products_delete_own" ON public.products;

CREATE POLICY "products_select_own"
    ON public.products
    FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "products_insert_own"
    ON public.products
    FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "products_update_own"
    ON public.products
    FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "products_delete_own"
    ON public.products
    FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ============================================================================
-- 3. Purchase Logs: type alignment, CHECK constraints, indexes, and RLS
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.purchase_logs'::regclass
          AND (
              c.conname = 'purchase_logs_vendor_name_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK\s*\(\s*\(*char_length\s*\(\s*b?trim\s*\(\s*"?vendor_name"?\s*(?:::\s*text\s*)?\)\s*\)\s*>\s*0\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.purchase_logs
            ADD CONSTRAINT purchase_logs_vendor_name_check CHECK (char_length(trim(vendor_name)) > 0);
    END IF;
END $$;

-- Alter margin_percent to DOUBLE PRECISION strictly before adding its CHECK constraint.
-- Monetary columns remain exact NUMERIC(12, 2) / NUMERIC(12, 3).
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_catalog.pg_attribute
        WHERE attrelid = 'public.purchase_logs'::regclass
          AND attname = 'margin_percent'
          AND NOT attisdropped
          AND atttypid <> 'double precision'::regtype
    ) THEN
        ALTER TABLE public.purchase_logs
            ALTER COLUMN margin_percent TYPE DOUBLE PRECISION
            USING margin_percent::DOUBLE PRECISION;
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.purchase_logs'::regclass
          AND (
              c.conname = 'purchase_logs_margin_percent_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK\s*\(\s*\(*"?margin_percent"?\s*>=\s*\(*(?:''-100''|-100)(?:\s*::\s*[a-z0-9_ ]+)?(?:\)*\s*::\s*[a-z0-9_ ]+)*\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.purchase_logs
            ADD CONSTRAINT purchase_logs_margin_percent_check CHECK (margin_percent >= -100);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_catalog.pg_constraint AS c
        WHERE c.conrelid = 'public.purchase_logs'::regclass
          AND (
              c.conname = 'purchase_logs_previous_unit_price_check'
              OR (
                  c.contype = 'c'
                  AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK\s*\(\s*\(*"?previous_unit_price"?\s+IS\s+NULL\)*\s+OR\s+\(*"?previous_unit_price"?\s*>=\s*\(*(?:''0''|0)(?:\s*::\s*[a-z0-9_ ]+)?(?:\)*\s*::\s*[a-z0-9_ ]+)*\s*\)*\s*\)$'
              )
          )
    ) THEN
        ALTER TABLE public.purchase_logs
            ADD CONSTRAINT purchase_logs_previous_unit_price_check CHECK (previous_unit_price IS NULL OR previous_unit_price >= 0);
    END IF;
END $$;

-- Drop superseded 001 indexes before creating canonical composite indexes
-- (standard CREATE INDEX IF NOT EXISTS used because migrations run in a transaction).
DROP INDEX IF EXISTS public.idx_purchase_logs_product_date;
DROP INDEX IF EXISTS public.idx_purchase_logs_vendor;

CREATE INDEX IF NOT EXISTS idx_purchase_logs_user_product_date
    ON public.purchase_logs (user_id, product_id, purchase_date DESC, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_purchase_logs_user_vendor
    ON public.purchase_logs (user_id, vendor_name);

ALTER TABLE public.purchase_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users manage own purchase logs" ON public.purchase_logs;
DROP POLICY IF EXISTS "purchase_logs_select_own" ON public.purchase_logs;
DROP POLICY IF EXISTS "purchase_logs_insert_own" ON public.purchase_logs;
DROP POLICY IF EXISTS "purchase_logs_update_own" ON public.purchase_logs;
DROP POLICY IF EXISTS "purchase_logs_delete_own" ON public.purchase_logs;

CREATE POLICY "purchase_logs_select_own"
    ON public.purchase_logs
    FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "purchase_logs_insert_own"
    ON public.purchase_logs
    FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "purchase_logs_update_own"
    ON public.purchase_logs
    FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "purchase_logs_delete_own"
    ON public.purchase_logs
    FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ============================================================================
-- 4. Supabase Storage: product-images bucket & storage.objects RLS policies
--    (Omit ALTER TABLE on storage.objects; Supabase owns and enables RLS on it.)
-- ============================================================================
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'product-images',
    'product-images',
    false,
    2097152,
    ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO UPDATE SET
    public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

DROP POLICY IF EXISTS "product_images_select_own" ON storage.objects;
DROP POLICY IF EXISTS "product_images_insert_own" ON storage.objects;
DROP POLICY IF EXISTS "product_images_update_own" ON storage.objects;
DROP POLICY IF EXISTS "product_images_delete_own" ON storage.objects;

CREATE POLICY "product_images_select_own"
    ON storage.objects
    FOR SELECT
    TO authenticated
    USING (
        bucket_id = 'product-images'
        AND (select auth.uid())::text = (storage.foldername(name))[1]
    );

CREATE POLICY "product_images_insert_own"
    ON storage.objects
    FOR INSERT
    TO authenticated
    WITH CHECK (
        bucket_id = 'product-images'
        AND (select auth.uid())::text = (storage.foldername(name))[1]
    );

CREATE POLICY "product_images_update_own"
    ON storage.objects
    FOR UPDATE
    TO authenticated
    USING (
        bucket_id = 'product-images'
        AND (select auth.uid())::text = (storage.foldername(name))[1]
    )
    WITH CHECK (
        bucket_id = 'product-images'
        AND (select auth.uid())::text = (storage.foldername(name))[1]
    );

CREATE POLICY "product_images_delete_own"
    ON storage.objects
    FOR DELETE
    TO authenticated
    USING (
        bucket_id = 'product-images'
        AND (select auth.uid())::text = (storage.foldername(name))[1]
    );
