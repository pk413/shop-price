"""Security & validation tests for Issue #9: rate limiting, password strength & CSRF."""

from fastapi.testclient import TestClient

from app.main import app
from app.routers.auth import _AUTH_ATTEMPTS

client = TestClient(app)


def test_register_requires_letter_and_number():
    _AUTH_ATTEMPTS.clear()
    res = client.post("/register", data={"email": "owner@shop.com", "password": "onlyletters"})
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
    for _ in range(10):
        client.post("/login", data={"email": "bad", "password": "x"})
    res = client.post("/login", data={"email": "bad", "password": "x"})
    assert res.status_code == 429
    assert "too many attempts" in res.text.lower()
    _AUTH_ATTEMPTS.clear()
