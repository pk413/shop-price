"""Tests for Issue #2: SQL migration schema and RLS policies."""

from pathlib import Path


def test_initial_schema_has_rls_and_composite_pk():
    sql = Path("supabase/migrations/001_initial_schema.sql").read_text(encoding="utf-8")
    assert "PRIMARY KEY (purchase_date, id)" in sql
    assert "ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE public.purchase_logs ENABLE ROW LEVEL SECURITY;" in sql
    assert "auth.uid() = user_id" in sql
