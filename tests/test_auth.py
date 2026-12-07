"""Tests for Issue #4: Supabase Auth routes & session cookie security."""

from collections import defaultdict, deque
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_login_page_renders():
    res = client.get("/login")
    assert res.status_code == 200
    assert "Store Owner Sign In" in res.text


def test_login_rejects_invalid_email():
    res = client.post("/login", data={"email": "not-an-email", "password": "password123"})
    assert res.status_code == 400
    assert "valid email" in res.text.lower()


@pytest.mark.parametrize(
    ("path", "operation", "success_status"),
    [("/login", "sign_in_with_password", 303), ("/register", "sign_up", 200)],
)
@pytest.mark.parametrize(
    ("email", "normalized"),
    [
        ("  OWNER+SHOP@STORES.EXAMPLE.COM  ", "owner+shop@stores.example.com"),
        ("owner@stores..example.com", "owner@stores..example.com"),
        ("owner@.example", None),
        ("owner@example.", None),
        ("owner@store@example.com", None),
        ("owner@stores.example\u00a0.com", None),
    ],
)
def test_auth_email_validation(path, operation, success_status, email, normalized):
    password = "Password1"
    with (
        patch("app.routers.auth._AUTH_ATTEMPTS", defaultdict(deque)),
        patch("app.routers.auth.get_supabase_client") as get_client,
    ):
        response = client.post(
            path, data={"email": email, "password": password}, follow_redirects=False
        )

    if normalized is None:
        assert response.status_code == 400
        assert "valid email" in response.text.lower()
        get_client.assert_not_called()
    else:
        assert response.status_code == success_status
        getattr(get_client.return_value.auth, operation).assert_called_once_with(
            {"email": normalized, "password": password}
        )


def test_register_rejects_short_password():
    res = client.post("/register", data={"email": "owner@shop.com", "password": "short"})
    assert res.status_code == 400
    assert "at least 8 characters" in res.text.lower()


def test_login_sets_httponly_cookie_on_success():
    mock_client = MagicMock()
    mock_client.auth.sign_in_with_password.return_value = SimpleNamespace(
        session=SimpleNamespace(access_token="jwt-token-123")
    )
    with patch("app.routers.auth.get_supabase_client", return_value=mock_client):
        res = client.post(
            "/login",
            data={"email": "owner@shop.com", "password": "password123"},
            follow_redirects=False,
        )
    assert res.status_code == 303
    assert res.headers["location"] == "/admin"
    assert "shopprice_access_token=jwt-token-123" in res.headers.get("set-cookie", "")
    assert "httponly" in res.headers.get("set-cookie", "").lower()


def test_logout_clears_cookie():
    res = client.post("/logout", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/"
