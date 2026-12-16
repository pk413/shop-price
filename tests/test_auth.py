"""Tests for Issue #4: Supabase Auth routes & session cookie security."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_login_page_renders():
    res = client.get("/login")
    assert res.status_code == 200
    assert "Store Owner Sign In" in res.text


def test_login_rejects_invalid_email():
    client.cookies.set("csrf_token", "test-csrf")
    res = client.post(
        "/login",
        data={"email": "not-an-email", "password": "password123", "csrf_token": "test-csrf"},
    )
    assert res.status_code == 400
    assert "valid email" in res.text.lower()


def test_register_rejects_short_password():
    client.cookies.set("csrf_token", "test-csrf")
    res = client.post(
        "/register",
        data={"email": "owner@shop.com", "password": "short", "csrf_token": "test-csrf"},
    )
    assert res.status_code == 400
    assert "at least 8 characters" in res.text.lower()


def test_login_sets_httponly_cookie_on_success():
    mock_client = MagicMock()
    mock_client.auth.sign_in_with_password.return_value = SimpleNamespace(
        session=SimpleNamespace(access_token="jwt-token-123")
    )
    with patch("app.routers.auth.get_supabase_client", return_value=mock_client):
        client.cookies.set("csrf_token", "test-csrf")
        res = client.post(
            "/login",
            data={"email": "owner@shop.com", "password": "password123", "csrf_token": "test-csrf"},
            follow_redirects=False,
        )
    assert res.status_code == 303
    assert res.headers["location"] == "/admin"
    assert "shopprice_access_token=jwt-token-123" in res.headers.get("set-cookie", "")
    assert "httponly" in res.headers.get("set-cookie", "").lower()


def test_logout_clears_cookie():
    client.cookies.set("csrf_token", "test-csrf")
    res = client.post("/logout", data={"csrf_token": "test-csrf"}, follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/"


def test_nav_hidden_when_unauthenticated_and_shown_when_logged_in():
    for path in ("/login", "/"):
        res = client.get(path)
        assert res.status_code == 200
        assert 'class="bottom-nav"' not in res.text

    client.cookies.set("csrf_token", "test-csrf")
    res_reg = client.post(
        "/register",
        data={"email": "owner@shop.com", "password": "short", "csrf_token": "test-csrf"},
    )
    assert res_reg.status_code == 400
    assert 'class="bottom-nav"' not in res_reg.text

    user = {"id": "u1", "email": "owner@shop.com"}
    with patch("app.main.get_current_user", return_value=user), \
         patch("app.routers.home.get_current_user", return_value=user):
        res_auth = client.get("/")
    assert res_auth.status_code == 200
    assert 'class="bottom-nav"' in res_auth.text


def test_get_current_user_caches_token_and_evicts_on_logout():
    from app.routers.auth import _USER_CACHE

    _USER_CACHE.clear()
    mock_client = MagicMock()
    mock_client.auth.get_user.return_value = SimpleNamespace(
        user=SimpleNamespace(id="u1", email="owner@shop.com")
    )

    with patch("app.routers.auth.get_supabase_client", return_value=mock_client):
        client.cookies.set("shopprice_access_token", "cached-jwt-1")
        client.get("/login")
        client.get("/login")
        assert mock_client.auth.get_user.call_count == 1

        client.cookies.set("csrf_token", "test-csrf")
        res_out = client.post("/logout", data={"csrf_token": "test-csrf"}, follow_redirects=False)
        assert res_out.status_code == 303
        assert "cached-jwt-1" not in _USER_CACHE
    client.cookies.clear()
