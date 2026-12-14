"""Tests for Issue #6: Admin page auth protection, category management & purchase logging."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_admin_redirects_when_unauthenticated():
    res = client.get("/admin", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"


def test_admin_renders_for_authenticated_user():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        res = client.get("/admin")
    assert res.status_code == 200
    assert "Log Vendor Purchase" in res.text
    assert "Purchase Logs" in res.text
    assert "Product Classification" in res.text
    assert "Number of Sheets Purchased" in res.text
    assert "Bidirectional Margin" in res.text
    assert "Save Product Data" in res.text


def test_admin_log_box_packaging_uses_multiplier():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Mysore Sandal Soap"}]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        client.cookies.set("csrf_token", "test-csrf-token")
        res = client.post(
            "/admin/log",
            data={
                "purchase_date": "2026-12-10",
                "product_name": "Mysore Sandal Soap",
                "vendor_name": "Sri Balaji",
                "bulk_format": "box",
                "vendor_bulk_price": "1080",
                "num_sheets": "3",
                "items_per_sheet": "12",
                "unit_type": "pcs",
                "margin_percent": "10",
                "csrf_token": "test-csrf-token",
            },
            follow_redirects=False,
        )
    assert res.status_code == 303
    inserted = mock_client.table.return_value.insert.call_args[0][0]
    assert inserted["quantity_per_bulk"] == "36"
    assert inserted["unit_cost_price"] == "30.00"
    assert inserted["vendor_bulk_price"] == "1080"
    assert inserted["selling_price_per_unit"] == "33.00"


def test_htmx_js_served_and_admin_partial_swap():
    js_res = client.get("/static/js/htmx.min.js")
    assert js_res.status_code == 200

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}):
        res_htmx = client.get("/admin", headers={"HX-Request": "true"})
    assert res_htmx.status_code == 200
    assert res_htmx.headers.get("vary") == "HX-Request"
    assert 'id="logs-table"' in res_htmx.text
    assert "<html" not in res_htmx.text.lower()
