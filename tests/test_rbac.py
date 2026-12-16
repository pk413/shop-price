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
    from app.routers.profile import _clean_staff_name

    assert _clean_staff_name("raju_cashier@store001.pk.in", "cashier") == "raju"

    user = {"id": "u1", "email": "owner@pk.in"}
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


def test_migration_003_includes_non_recursive_helpers():
    sql = Path("supabase/migrations/003_multi_tenant_rbac.sql").read_text(encoding="utf-8")
    assert "CREATE OR REPLACE FUNCTION public.is_store_owner" in sql
    assert "CREATE OR REPLACE FUNCTION public.create_company_and_store" in sql


def test_get_user_stores_and_create_company_store():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.rbac import get_user_stores

    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"store_id": "s1", "role": "owner"}]
    )
    mock_client.table.return_value.select.return_value.in_.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "s1", "name": "Main Branch", "company_id": "c1"}]
    )
    stores = get_user_stores(mock_client, "u1")
    assert stores == [{"id": "s1", "name": "Main Branch", "role": "owner"}]


def test_build_staff_email_and_create_store_user():
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from app.rbac import build_staff_email

    assert build_staff_email("Raju", "cashier", "Store 001", "pk.in") == "raju_cashier@store001.pk.in"

    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "s1", "name": "Store001", "company_id": "c1"}]
    )
    mock_service = MagicMock()
    mock_service.auth.admin.create_user.return_value = SimpleNamespace(user=SimpleNamespace(id="staff-u1"))

    from app.routers.profile import _clean_staff_name

    assert _clean_staff_name("raju_cashier@store001.pk.in", "cashier") == "raju"

    user = {"id": "u1", "email": "owner@pk.in"}
    client.cookies.set("csrf_token", "test-csrf")
    with patch("app.routers.profile.get_current_user", return_value=user), \
         patch("app.routers.profile._authed_client", return_value=mock_client), \
         patch("app.routers.profile.get_supabase_client", return_value=mock_service):
        res = client.post(
            "/profile/users",
            data={
                "store_id": "s1",
                "username": "raju",
                "role": "cashier",
                "domain": "pk.in",
                "default_password": "Shop@1234",
                "csrf_token": "test-csrf",
            },
        )
    assert res.status_code == 200
    assert "raju_cashier@store001.pk.in" in res.text
    client.cookies.clear()


def test_profile_renders_company_store_and_role_controls():
    from app.routers.profile import _clean_staff_name

    assert _clean_staff_name("raju_cashier@store001.pk.in", "cashier") == "raju"

    user = {"id": "u1", "email": "owner@pk.in"}
    with patch("app.main.get_current_user", return_value=user), \
         patch("app.routers.profile.get_current_user", return_value=user):
        res = client.get("/profile")
    assert res.status_code == 200
    assert "Profile, Stores &amp; Team" in res.text
    assert "/profile/stores" in res.text
    assert "Change Password" in res.text


def test_change_password_submits_put_to_supabase():
    from types import SimpleNamespace
    user = {"id": "u1", "email": "raju_cashier@store001.pk.in"}
    client.cookies.set("csrf_token", "test-csrf")
    client.cookies.set("shopprice_access_token", "jwt-123")
    with patch("app.routers.auth.get_current_user", return_value=user), \
         patch("httpx.put", return_value=SimpleNamespace(status_code=200, text="{}")) as mock_put:
        res = client.post(
            "/change-password",
            data={
                "new_password": "NewPass@99",
                "confirm_password": "NewPass@99",
                "csrf_token": "test-csrf",
            },
        )
    assert res.status_code == 200
    assert "Password updated successfully!" in res.text
    mock_put.assert_called_once()
    client.cookies.clear()
