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


def test_htmx_js_served_and_admin_partial_swap():
    js_res = client.get("/static/js/htmx.min.js")
    assert js_res.status_code == 200

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}):
        res_htmx = client.get("/admin", headers={"HX-Request": "true"})
    assert res_htmx.status_code == 200
    assert "HX-Request" in (res_htmx.headers.get("vary") or "")
    assert 'id="logs-table"' in res_htmx.text
    assert "<html" not in res_htmx.text.lower()


def test_admin_suggestions_products_and_vendors():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": "p1",
                "name": "Toor Dal",
                "category_id": "c1",
                "unit_type": "kg",
                "is_weight_based": True,
                "image_url": "",
            }
        ]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[
            {
                "product_id": "p1",
                "vendor_name": "Sri Balaji Wholesalers",
                "bulk_format": "bag",
                "quantity_per_bulk": "30",
                "margin_percent": 0.0,
            }
        ]
    )

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        prod_res = client.get("/admin/suggestions/products?q=toor")
        assert prod_res.status_code == 200
        prods = prod_res.json()["products"]
        assert len(prods) == 1
        assert prods[0]["classification"] == "weight"
        assert prods[0]["vendor_name"] == "Sri Balaji Wholesalers"
        assert prods[0]["margin_percent"] == "0.0"
        assert prods[0]["has_image"] is False

        short_v = client.get("/admin/suggestions/vendors?q=sr")
        assert short_v.status_code == 200
        assert short_v.json()["vendors"] == []

        long_v = client.get("/admin/suggestions/vendors?q=sri")
        assert long_v.status_code == 200
        assert long_v.json()["vendors"] == ["Sri Balaji Wholesalers"]


def test_admin_log_requires_image_only_when_existing_product_has_none():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.ilike.return_value.limit.return_value.execute.return_value = SimpleNamespace(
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


def test_admin_log_existing_product_without_image_uploads_and_updates():
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (2, 2), color="red").save(buf, format="PNG")
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.ilike.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Toor Dal", "image_url": ""}]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_bucket = mock_client.storage.from_.return_value
    mock_bucket.get_public_url.return_value = "https://example.supabase.co/storage/v1/object/public/product-images/u1/dal.png"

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
            files={"product_image": ("dal.png", buf.getvalue(), "image/png")},
            follow_redirects=False,
        )
    assert res.status_code == 303
    mock_bucket.upload.assert_called_once()
    assert mock_bucket.upload.call_args[0][0].startswith("u1/")
    mock_client.table.return_value.update.assert_called_once_with(
        {"image_url": "https://example.supabase.co/storage/v1/object/public/product-images/u1/dal.png"}
    )


def test_admin_log_existing_product_reports_save_failure_when_upload_returns_none():
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (2, 2), color="red").save(buf, format="PNG")
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.ilike.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Toor Dal", "image_url": ""}]
    )
    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client), \
         patch("app.routers.admin.upload_product_image", return_value=None):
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
            files={"product_image": ("dal.png", buf.getvalue(), "image/png")},
        )
    assert res.status_code == 400
    assert "failed to save the product image" in res.text.lower()


def test_admin_log_existing_product_updates_category_id():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "cat-2"}]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.ilike.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Toor Dal", "image_url": "https://cdn.example.com/dal.png"}]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "cat-2"}]
    )
    mock_client.table.return_value.select.return_value.eq.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        client.cookies.set("csrf_token", "test-csrf-token")
        res = client.post(
            "/admin/log",
            data={
                "purchase_date": "2026-12-10",
                "product_name": "Toor Dal",
                "category_id": "cat-2",
                "vendor_name": "Sri Balaji",
                "bulk_format": "bag",
                "vendor_bulk_price": "3000",
                "quantity_per_bulk": "30",
                "unit_type": "kg",
                "margin_percent": "15",
                "csrf_token": "test-csrf-token",
            },
            follow_redirects=False,
        )
    assert res.status_code == 303
    mock_client.table.return_value.update.assert_called_once_with({"category_id": "cat-2"})


def test_archive_and_restore_product_preserves_logs_and_blocks_cashier():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Old Soap", "unit_type": "pcs"}]
    )

    owner = {"id": "u1", "email": "owner@pk.in"}
    client.cookies.set("csrf_token", "test-csrf")
    with patch("app.routers.admin.get_current_user", return_value=owner), \
         patch("app.routers.admin.get_request_role", return_value="manager"), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        res_arch = client.post("/admin/products/p1/archive", data={"csrf_token": "test-csrf"}, follow_redirects=False)
        assert res_arch.status_code == 303
        res_page = client.get("/admin/archived")
        assert res_page.status_code == 200
        assert "Old Soap" in res_page.text
        res_rest = client.post("/admin/products/p1/restore", data={"csrf_token": "test-csrf"}, follow_redirects=False)
        assert res_rest.status_code == 303

    with patch("app.routers.admin.get_current_user", return_value=owner), \
         patch("app.routers.admin.get_request_role", return_value="cashier"):
        assert client.post("/admin/products/p1/archive", data={"csrf_token": "test-csrf"}).status_code == 403
        assert client.get("/admin/archived").status_code == 403
    client.cookies.clear()
