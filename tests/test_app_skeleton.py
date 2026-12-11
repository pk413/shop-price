"""Tests for Issue #1: FastAPI skeleton and PWA foundation."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "ShopPrice"


def test_home_renders():
    response = client.get("/")
    assert response.status_code == 200
    assert "ShopPrice" in response.text
    assert "/static/manifest.json" in response.text


def test_offline_page_renders():
    response = client.get("/offline")
    assert response.status_code == 200
    assert "offline" in response.text.lower()


def test_pwa_manifest_and_sw():
    manifest = client.get("/static/manifest.json")
    assert manifest.status_code == 200
    data = manifest.json()
    assert data["short_name"] == "ShopPrice"
    for icon in data["icons"]:
        res = client.get(icon["src"])
        assert res.status_code == 200
        assert res.headers.get("content-type", "").startswith("image/png")

    sw = client.get("/static/sw.js")
    assert sw.status_code == 200
    assert "shopprice-v3" in sw.text

    fav = client.get("/favicon.ico")
    assert fav.status_code == 200
    assert fav.headers.get("content-type", "").startswith("image/png")
