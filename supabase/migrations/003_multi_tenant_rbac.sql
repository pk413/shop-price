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

CREATE OR REPLACE FUNCTION public.is_store_owner(p_store_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.store_memberships
    WHERE store_id = p_store_id
      AND user_id = (select auth.uid())
      AND role = 'owner'
  );
$$;

DROP POLICY IF EXISTS store_memberships_insert_own ON public.store_memberships;
CREATE POLICY store_memberships_insert_own ON public.store_memberships
    FOR INSERT TO authenticated
    WITH CHECK (
        (select auth.uid()) = user_id
        OR public.is_store_owner(store_id)
    );

DROP POLICY IF EXISTS store_memberships_update_owner ON public.store_memberships;
CREATE POLICY store_memberships_update_owner ON public.store_memberships
    FOR UPDATE TO authenticated
    USING (public.is_store_owner(store_id))
    WITH CHECK (public.is_store_owner(store_id));

CREATE OR REPLACE FUNCTION public.create_company_and_store(
    p_company_name TEXT,
    p_store_name TEXT
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_uid UUID := (select auth.uid());
    v_comp_id UUID;
    v_store_id UUID;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;
    INSERT INTO public.companies (name) VALUES (trim(p_company_name)) RETURNING id INTO v_comp_id;
    INSERT INTO public.stores (company_id, name) VALUES (v_comp_id, trim(p_store_name)) RETURNING id INTO v_store_id;
    INSERT INTO public.store_memberships (user_id, company_id, store_id, role)
    VALUES (v_uid, v_comp_id, v_store_id, 'owner');
    RETURN v_store_id;
END;
$$;
GRANT EXECUTE ON FUNCTION public.create_company_and_store(TEXT, TEXT) TO authenticated;

CREATE OR REPLACE FUNCTION public.is_store_member(p_store_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT p_store_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.store_memberships
    WHERE store_id = p_store_id
      AND user_id = (select auth.uid())
  );
$$;

CREATE OR REPLACE FUNCTION public.has_store_write_access(p_store_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT p_store_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM public.store_memberships
    WHERE store_id = p_store_id
      AND user_id = (select auth.uid())
      AND role IN ('owner', 'manager')
  );
$$;

DROP POLICY IF EXISTS store_memberships_select_own ON public.store_memberships;
CREATE POLICY store_memberships_select_own ON public.store_memberships
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id OR public.is_store_owner(store_id));

DROP POLICY IF EXISTS store_memberships_delete_owner ON public.store_memberships;
CREATE POLICY store_memberships_delete_owner ON public.store_memberships
    FOR DELETE TO authenticated
    USING (public.is_store_owner(store_id) AND (select auth.uid()) <> user_id);

DROP POLICY IF EXISTS categories_select_own ON public.categories;
CREATE POLICY categories_select_own ON public.categories
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id OR public.is_store_member(store_id));

DROP POLICY IF EXISTS products_select_own ON public.products;
CREATE POLICY products_select_own ON public.products
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id OR public.is_store_member(store_id));

DROP POLICY IF EXISTS purchase_logs_select_own ON public.purchase_logs;
CREATE POLICY purchase_logs_select_own ON public.purchase_logs
    FOR SELECT TO authenticated
    USING ((select auth.uid()) = user_id OR public.is_store_member(store_id));

CREATE OR REPLACE FUNCTION public.get_store_staff()
RETURNS TABLE (
    membership_id UUID,
    store_id UUID,
    store_name TEXT,
    staff_email TEXT,
    role TEXT,
    is_self BOOLEAN
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT
    m.id AS membership_id,
    m.store_id,
    s.name AS store_name,
    COALESCE(u.email::TEXT, 'unknown') AS staff_email,
    m.role,
    (m.user_id = (select auth.uid())) AS is_self
  FROM public.store_memberships m
  JOIN public.stores s ON s.id = m.store_id
  LEFT JOIN auth.users u ON u.id = m.user_id
  WHERE public.is_store_owner(m.store_id)
  ORDER BY s.name, m.created_at;
$$;
GRANT EXECUTE ON FUNCTION public.get_store_staff() TO authenticated;

ALTER TABLE public.companies ADD COLUMN IF NOT EXISTS created_by UUID DEFAULT auth.uid();

DROP POLICY IF EXISTS companies_select_member ON public.companies;
CREATE POLICY companies_select_member ON public.companies
    FOR SELECT TO authenticated
    USING (
        created_by = (select auth.uid())
        OR EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.company_id = companies.id
              AND m.user_id = (select auth.uid())
        )
    );

CREATE OR REPLACE FUNCTION public.create_store_for_company(
    p_company_id UUID,
    p_store_name TEXT
)
RETURNS UUID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    v_uid UUID := (select auth.uid());
    v_store_id UUID;
BEGIN
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'Authentication required';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM public.companies
        WHERE id = p_company_id AND (created_by = v_uid OR EXISTS (
            SELECT 1 FROM public.store_memberships m
            WHERE m.company_id = p_company_id AND m.user_id = v_uid AND m.role = 'owner'
        ))
    ) THEN
        RAISE EXCEPTION 'Not authorized for this company';
    END IF;
    INSERT INTO public.stores (company_id, name) VALUES (p_company_id, trim(p_store_name)) RETURNING id INTO v_store_id;
    INSERT INTO public.store_memberships (user_id, company_id, store_id, role)
    VALUES (v_uid, p_company_id, v_store_id, 'owner');
    UPDATE public.categories SET store_id = v_store_id, company_id = p_company_id WHERE user_id = v_uid AND store_id IS NULL;
    UPDATE public.products SET store_id = v_store_id, company_id = p_company_id WHERE user_id = v_uid AND store_id IS NULL;
    UPDATE public.purchase_logs SET store_id = v_store_id, company_id = p_company_id WHERE user_id = v_uid AND store_id IS NULL;
    RETURN v_store_id;
END;
$$;
GRANT EXECUTE ON FUNCTION public.create_store_for_company(UUID, TEXT) TO authenticated;
