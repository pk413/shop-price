-- Migration 003: Multi-Company, Multi-Store & Role-Based Access Control (RBAC)
-- Free-tier Supabase PostgreSQL with Row Level Security (RLS)

CREATE TABLE IF NOT EXISTS public.companies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name TEXT NOT NULL CHECK (char_length(trim(name)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.stores (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL REFERENCES public.companies(id) ON DELETE CASCADE,
    name TEXT NOT NULL CHECK (char_length(trim(name)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.store_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    company_id UUID NOT NULL REFERENCES public.companies(id) ON DELETE CASCADE,
    store_id UUID NOT NULL REFERENCES public.stores(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'manager', 'cashier')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, store_id)
);

ALTER TABLE public.categories
    ADD COLUMN IF NOT EXISTS company_id UUID REFERENCES public.companies(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS store_id UUID REFERENCES public.stores(id) ON DELETE SET NULL;

ALTER TABLE public.products
    ADD COLUMN IF NOT EXISTS company_id UUID REFERENCES public.companies(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS store_id UUID REFERENCES public.stores(id) ON DELETE SET NULL;

ALTER TABLE public.purchase_logs
    ADD COLUMN IF NOT EXISTS company_id UUID REFERENCES public.companies(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS store_id UUID REFERENCES public.stores(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_stores_company_id ON public.stores (company_id);
CREATE INDEX IF NOT EXISTS idx_store_memberships_user_id ON public.store_memberships (user_id);
CREATE INDEX IF NOT EXISTS idx_store_memberships_store_id ON public.store_memberships (store_id);

ALTER TABLE public.companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.store_memberships ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS companies_select_member ON public.companies;
CREATE POLICY companies_select_member ON public.companies
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.company_id = companies.id
              AND m.user_id = (select auth.uid())
        )
    );

DROP POLICY IF EXISTS stores_select_member ON public.stores;
CREATE POLICY stores_select_member ON public.stores
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.store_id = stores.id
              AND m.user_id = (select auth.uid())
        )
    );

DROP POLICY IF EXISTS store_memberships_select_own ON public.store_memberships;
CREATE POLICY store_memberships_select_own ON public.store_memberships
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id);

DROP POLICY IF EXISTS companies_insert_auth ON public.companies;
CREATE POLICY companies_insert_auth ON public.companies
    FOR INSERT TO authenticated
    WITH CHECK (true);

DROP POLICY IF EXISTS stores_insert_auth ON public.stores;
CREATE POLICY stores_insert_auth ON public.stores
    FOR INSERT TO authenticated
    WITH CHECK (true);

DROP POLICY IF EXISTS store_memberships_insert_own ON public.store_memberships;
CREATE POLICY store_memberships_insert_own ON public.store_memberships
    FOR INSERT TO authenticated
    WITH CHECK (
        (select auth.uid()) = user_id
        OR EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.store_id = store_memberships.store_id
              AND m.user_id = (select auth.uid())
              AND m.role = 'owner'
        )
    );

DROP POLICY IF EXISTS store_memberships_update_owner ON public.store_memberships;
CREATE POLICY store_memberships_update_owner ON public.store_memberships
    FOR UPDATE TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.store_id = store_memberships.store_id
              AND m.user_id = (select auth.uid())
              AND m.role = 'owner'
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.store_id = store_memberships.store_id
              AND m.user_id = (select auth.uid())
              AND m.role = 'owner'
        )
    );
