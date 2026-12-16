-- Migration 004: Soft-archive products from Home page while preserving purchase_logs
ALTER TABLE public.products
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true;
