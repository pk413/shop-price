-- ShopPrice Initial Schema & Row Level Security (RLS)
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Categories table
CREATE TABLE IF NOT EXISTS public.categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, name)
);

-- 2. Products table
CREATE TABLE IF NOT EXISTS public.products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL,
    category_id UUID REFERENCES public.categories(id) ON DELETE SET NULL,
    image_url TEXT,
    unit_type TEXT NOT NULL DEFAULT 'kg',
    is_weight_based BOOLEAN NOT NULL DEFAULT true,
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Purchase Logs table (composite PK with purchase_date)
CREATE TABLE IF NOT EXISTS public.purchase_logs (
    purchase_date DATE NOT NULL,
    id UUID NOT NULL DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES public.products(id) ON DELETE CASCADE,
    vendor_name TEXT NOT NULL,
    bulk_format TEXT NOT NULL CHECK (bulk_format IN ('bag', 'box', 'sheets', 'pieces')),
    vendor_bulk_price NUMERIC(12, 2) NOT NULL CHECK (vendor_bulk_price >= 0),
    quantity_per_bulk NUMERIC(12, 3) NOT NULL CHECK (quantity_per_bulk > 0),
    unit_cost_price NUMERIC(12, 2) NOT NULL CHECK (unit_cost_price >= 0),
    margin_percent NUMERIC(8, 2) NOT NULL,
    selling_price_per_unit NUMERIC(12, 2) NOT NULL CHECK (selling_price_per_unit >= 0),
    previous_unit_price NUMERIC(12, 2),
    price_trend TEXT NOT NULL DEFAULT 'stable' CHECK (price_trend IN ('hike', 'drop', 'stable')),
    user_id UUID NOT NULL DEFAULT auth.uid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (purchase_date, id)
);

-- Indexes for fast filtering
CREATE INDEX IF NOT EXISTS idx_products_user_name ON public.products (user_id, name);
CREATE INDEX IF NOT EXISTS idx_purchase_logs_product_date ON public.purchase_logs (product_id, purchase_date DESC);
CREATE INDEX IF NOT EXISTS idx_purchase_logs_vendor ON public.purchase_logs (user_id, vendor_name);

-- Enable Row Level Security (RLS) on all tables
ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.purchase_logs ENABLE ROW LEVEL SECURITY;

-- Least-privilege RLS policies
CREATE POLICY "Users manage own categories"
    ON public.categories FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users manage own products"
    ON public.products FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users manage own purchase logs"
    ON public.purchase_logs FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);
