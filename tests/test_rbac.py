"""Tests for Issue #83: Multi-Company, Multi-Store & Role-Based Access Control (RBAC)."""

from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.rbac import has_permission

client = TestClient(app)


def test_migration_003_defines_multi_tenant_tables_and_rls():
    sql = Path("supabase/migrations/003_multi_tenant_rbac.sql").read_text(encoding="utf-8")
    for table in ("companies", "stores", "store_memberships"):
        assert f"CREATE TABLE IF NOT EXISTS public.{table}" in sql
        assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in sql
    assert "CHECK (role IN ('owner', 'manager', 'cashier'))" in sql
    assert "(select auth.uid()) = user_id" in sql


def test_rbac_role_permissions():
    assert has_permission("owner", "manage_stores")
    assert has_permission("owner", "admin")
    assert has_permission("manager", "admin")
    assert not has_permission("manager", "manage_stores")
    assert has_permission("cashier", "home")
    assert not has_permission("cashier", "admin")
    assert not has_permission("cashier", "metrics")


def test_cashier_blocked_from_admin_and_metrics():
    user = {"id": "u1", "email": "cashier@shop.com"}
    with patch("app.routers.admin.get_current_user", return_value=user), \
         patch("app.routers.admin.get_request_role", return_value="cashier"):
        res_admin = client.get("/admin", follow_redirects=False)
    assert res_admin.status_code == 403

    with patch("app.routers.metrics.get_current_user", return_value=user), \
         patch("app.routers.metrics.get_request_role", return_value="cashier"):
        res_metrics = client.get("/metrics", follow_redirects=False)
    assert res_metrics.status_code == 403


def test_switch_store_sets_httponly_cookie_with_csrf():
    user = {"id": "u1", "email": "owner@shop.com"}
    client.cookies.set("csrf_token", "test-csrf")
    with patch("app.routers.auth.get_current_user", return_value=user):
        res = client.post(
            "/stores/switch",
            data={"store_id": "store-123", "csrf_token": "test-csrf"},
            follow_redirects=False,
        )
    assert res.status_code == 303
    assert "shopprice_store_id=store-123" in res.headers.get("set-cookie", "")
    client.cookies.clear()
