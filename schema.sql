-- ShopPrice Authoritative Supabase PostgreSQL Schema & Row Level Security (RLS)
-- Idempotent DDL following Supabase Postgres Best Practices:
--   * Exact NUMERIC types for all monetary prices and quantities (never FLOAT/REAL for prices)
--   * DOUBLE PRECISION allowed for margin_percent with CHECK (margin_percent >= -100)
--   * Composite PRIMARY KEY (purchase_date, id) on purchase_logs
--   * Explicit least-privilege RLS policies TO authenticated using (select auth.uid()) = user_id
--   * Dedicated indexes for FK columns, RLS filters, and composite query paths
--   * Hardened product-images Storage bucket & storage.objects RLS policies

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================================
-- 1. Categories
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (char_length(trim(name)) > 0),
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, name)
);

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
-- 2. Products
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (char_length(trim(name)) > 0),
    category_id UUID REFERENCES public.categories(id) ON DELETE SET NULL,
    image_url TEXT,
    unit_type TEXT NOT NULL DEFAULT 'kg' CHECK (unit_type IN ('kg', 'g', 'L', 'ml', 'pcs')),
    is_weight_based BOOLEAN NOT NULL DEFAULT true,
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, name)
);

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
-- 3. Purchase Logs (Composite Primary Key: purchase_date, id)
-- ============================================================================
CREATE TABLE IF NOT EXISTS public.purchase_logs (
    purchase_date DATE NOT NULL,
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES public.products(id) ON DELETE CASCADE,
    vendor_name TEXT NOT NULL CHECK (char_length(trim(vendor_name)) > 0),
    bulk_format TEXT NOT NULL CHECK (bulk_format IN ('bag', 'box', 'sheets', 'pieces')),
    vendor_bulk_price NUMERIC(12, 2) NOT NULL CHECK (vendor_bulk_price >= 0),
    quantity_per_bulk NUMERIC(12, 3) NOT NULL CHECK (quantity_per_bulk > 0),
    unit_cost_price NUMERIC(12, 2) NOT NULL CHECK (unit_cost_price >= 0),
    margin_percent DOUBLE PRECISION NOT NULL CHECK (margin_percent >= -100),
    selling_price_per_unit NUMERIC(12, 2) NOT NULL CHECK (selling_price_per_unit >= 0),
    previous_unit_price NUMERIC(12, 2) CHECK (previous_unit_price IS NULL OR previous_unit_price >= 0),
    price_trend TEXT NOT NULL DEFAULT 'stable' CHECK (price_trend IN ('hike', 'drop', 'stable')),
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (purchase_date, id)
);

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
-- 4. Supabase Storage: product-images Bucket & RLS Policies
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
