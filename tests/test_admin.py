"""Tests for Issue #6: Admin page auth protection, category management & purchase logging."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from httpx import Client, MockTransport, Response
from postgrest import SyncPostgrestClient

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
        data=[{"id": "p1", "name": "Mysore Sandal Soap", "image_url": "https://cdn.example.com/soap.png"}]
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


def test_admin_product_suggestions_page_catalog_and_include_latest_log():
    products = [
        {"id": f"p{i}", "name": f"Product {i:03}", "purchase_logs": []}
        for i in range(120)
    ]
    products[-1].update(
        name="Product 119 Soap",
        purchase_logs=[{
            "vendor_name": "Sri Balaji",
            "bulk_format": "box",
            "quantity_per_bulk": 36,
            "margin_percent": 0,
        }],
    )
    offsets = []

    def respond(request):
        assert request.url.path == "/products"
        params = request.url.params
        assert params["user_id"] == params["purchase_logs.user_id"] == "eq.u1"
        assert "purchase_logs(vendor_name,bulk_format,quantity_per_bulk,margin_percent)" in params["select"]
        assert params["purchase_logs.limit"] == "1"
        assert params["purchase_logs.order"] == "purchase_date.desc,created_at.desc,id.desc"
        assert params["order"] == "id.asc"
        offset, = params.get_list("offset")
        offset = int(offset)
        offsets.append(offset)
        return Response(200, json=products[offset:offset + 70])

    with Client(transport=MockTransport(respond)) as session:
        db = SyncPostgrestClient("http://supabase.test")
        db.session.close()
        db.session = session
        with patch("app.routers.admin.get_current_user", return_value={"id": "u1"}), \
             patch("app.routers.admin._get_authed_client", return_value=db):
            preload = client.get("/admin/suggestions/products").json()["products"]
            filtered = client.get("/admin/suggestions/products?q=SOAP").json()["products"]

    assert offsets == [0, 70, 120, 0, 70, 120]
    assert len(preload) == len(products)
    assert filtered == [preload[-1]]
    assert filtered[0] == {
        "name": "Product 119 Soap",
        "category_id": "",
        "unit_type": "kg",
        "has_image": False,
        "vendor_name": "Sri Balaji",
        "bulk_format": "box",
        "quantity_per_bulk": "36",
        "margin_percent": "0",
    }
    assert preload[0]["bulk_format"] == "bag"


def test_admin_vendor_suggestions():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"vendor_name": "Sri Balaji"}, {"vendor_name": "Metro Cash"}]
    )

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        short_v = client.get("/admin/suggestions/vendors?q=sr")
        assert short_v.status_code == 200
        assert short_v.json()["vendors"] == []

        long_v = client.get("/admin/suggestions/vendors?q=sri")
        assert long_v.status_code == 200
        assert long_v.json()["vendors"] == ["Sri Balaji"]


def test_admin_log_requires_image_when_existing_product_has_none():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Toor Dal", "image_url": ""}]
    )
    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        client.cookies.set("csrf_token", "test-csrf-token")
        res = client.post(
            "/admin/log",
            data={
                "purchase_date": "2026-12-10",
                "product_name": "Toor Dal",
                "vendor_name": "Sri Balaji",
                "bulk_format": "bag",
                "vendor_bulk_price": "3000",
                "quantity_per_bulk": "30",
                "unit_type": "kg",
                "margin_percent": "15",
                "csrf_token": "test-csrf-token",
            },
        )
    assert res.status_code == 400
    assert "please upload a product image" in res.text.lower()
