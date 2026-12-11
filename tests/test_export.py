"""Tests for Issue #12: CSV export of purchase logs."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_export_redirects_when_unauthenticated():
    res = client.get("/admin/export", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"


def test_export_returns_csv_for_authenticated_user():
    mock_ctx = {
        "logs": [
            {
                "purchase_date": "2026-12-01",
                "product_name": "Toor Dal",
                "vendor_name": "Mahavir",
                "bulk_format": "bag",
                "vendor_bulk_price": 3000,
                "quantity_per_bulk": 25,
                "unit_cost_price": 120,
                "margin_percent": 15,
                "selling_price_per_unit": 138,
                "price_trend": "hike",
            }
        ]
    }
    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._load_admin_context", return_value=mock_ctx):
        res = client.get("/admin/export")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert "Toor Dal" in res.text
    assert "Date,Product,Vendor" in res.text
