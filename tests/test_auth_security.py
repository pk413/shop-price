"""Security & validation tests for Issue #9: rate limiting, password strength & CSRF."""

from fastapi.testclient import TestClient

from app.main import app
from app.routers.auth import _AUTH_ATTEMPTS

client = TestClient(app)


def test_register_requires_letter_and_number():
    _AUTH_ATTEMPTS.clear()
    client.cookies.set("csrf_token", "test-csrf")
    res = client.post(
        "/register",
        data={"email": "owner@shop.com", "password": "onlyletters", "csrf_token": "test-csrf"},
    )
    assert res.status_code == 400
    assert "letter and a number" in res.text.lower()


def test_login_blocks_cross_site_csrf():
    _AUTH_ATTEMPTS.clear()
    res = client.post(
        "/login",
        data={"email": "owner@shop.com", "password": "Password1"},
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert res.status_code == 403


def test_login_rate_limiting():
    _AUTH_ATTEMPTS.clear()
    client.cookies.set("csrf_token", "test-csrf")
    for _ in range(10):
        client.post("/login", data={"email": "bad", "password": "x", "csrf_token": "test-csrf"})
    res = client.post("/login", data={"email": "bad", "password": "x", "csrf_token": "test-csrf"})
    assert res.status_code == 429
    assert "too many attempts" in res.text.lower()
    _AUTH_ATTEMPTS.clear()


def test_csrf_missing_or_mismatched_rejected():
    client.cookies.set("csrf_token", "expected-token")
    res = client.post(
        "/login",
        data={"email": "owner@shop.com", "password": "Password1", "csrf_token": "wrong-token"},
    )
    assert res.status_code == 403


def test_csrf_htmx_header_accepted():
    client.cookies.set("csrf_token", "htmx-token")
    res = client.post(
        "/logout",
        headers={"X-CSRF-Token": "htmx-token"},
        follow_redirects=False,
    )
    assert res.status_code == 303


def test_security_headers_present():
    res = client.get("/offline")
    assert res.status_code == 200
    assert "default-src 'self'" in res.headers.get("content-security-policy", "")
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=(self)" in res.headers.get("permissions-policy", "")


def test_authenticated_responses_have_no_store_headers():
    from unittest.mock import patch

    with patch("app.main.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}):
        res = client.get("/offline")
    assert res.status_code == 200
    assert res.headers.get("cache-control") == "no-store, private"
    assert res.headers.get("x-robots-tag") == "noindex, nofollow"
