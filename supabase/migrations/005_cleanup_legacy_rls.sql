-- Drop legacy 001 ALL/public RLS policies superseded by 002/003 authenticated policies
DROP POLICY IF EXISTS "Users manage own categories" ON public.categories;
DROP POLICY IF EXISTS "Users manage own products" ON public.products;
DROP POLICY IF EXISTS "Users manage own purchase logs" ON public.purchase_logs;

-- Tighten companies insert policy to enforce creator ownership
DROP POLICY IF EXISTS "companies_insert_auth" ON public.companies;
CREATE POLICY "companies_insert_auth"
    ON public.companies
    FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = created_by);
