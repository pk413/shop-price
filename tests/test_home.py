"""Tests for Issue #5: Home page search, dynamic categories, and sub-prices."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _mock_home_supabase():
    mock_client = MagicMock()

    def table_side_effect(name: str):
        tbl = MagicMock()
        if name == "categories":
            tbl.select.return_value.order.return_value.execute.return_value = SimpleNamespace(
                data=[
                    {"id": "c1", "name": "Pulses"},
                    {"id": "c2", "name": "Unused Category"},
                ]
            )
        elif name == "products":
            tbl.select.return_value.order.return_value.execute.return_value = SimpleNamespace(
                data=[
                    {
                        "id": "p1",
                        "name": "Toor Dal",
                        "category_id": "c1",
                        "image_url": "",
                        "unit_type": "kg",
                        "is_weight_based": True,
                    }
                ]
            )
        elif name == "purchase_logs":
            tbl.select.return_value.in_.return_value.order.return_value.order.return_value.execute.return_value = SimpleNamespace(
                data=[
                    {"product_id": "p1", "selling_price_per_unit": 140.00, "purchase_date": "2026-12-01", "created_at": "2026-12-01T10:00:00Z"}
                ]
            )
        return tbl

    mock_client.table.side_effect = table_side_effect
    return mock_client


def test_home_unauthenticated_renders_login():
    res = client.get("/")
    assert res.status_code == 200
    assert "Store Sign In" in res.text


def test_home_shows_active_categories_and_sub_prices():
    with patch("app.routers.home.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.home.get_supabase_client", return_value=_mock_home_supabase()):
        res = client.get("/")
    assert res.status_code == 200
    assert "Toor Dal" in res.text
    assert "Pulses" in res.text
    assert "Unused Category" not in res.text
    assert "₹70.00" in res.text
    assert "₹35.00" in res.text
    assert "₹14.00" in res.text


def test_home_search_filters_by_product_name():
    with patch("app.routers.home.get_supabase_client", return_value=_mock_home_supabase()):
        res = client.get("/?q=Rice")
    assert res.status_code == 200
    assert "Toor Dal" not in res.text


def test_home_htmx_partial_swap_and_vary_header():
    with patch("app.routers.home.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}):
        res_full = client.get("/")
        assert res_full.status_code == 200
        assert "HX-Request" in (res_full.headers.get("vary") or "")

        res_htmx = client.get("/", headers={"HX-Request": "true"})
        assert res_htmx.status_code == 200
        assert res_htmx.headers.get("vary") == "HX-Request"
        assert 'id="product-grid"' in res_htmx.text
        assert "<html" not in res_htmx.text.lower()
