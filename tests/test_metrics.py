"""Tests for Issue #7: Metrics page auth protection and hike/drop/stable counts."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_metrics_redirects_when_unauthenticated():
    res = client.get("/metrics", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"


def test_metrics_renders_hike_drop_counts():
    mock_client = MagicMock()

    def table_side_effect(name: str):
        tbl = MagicMock()
        if name == "products":
            tbl.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(
                data=[
                    {"id": "p1", "name": "Toor Dal", "unit_type": "kg"},
                    {"id": "p2", "name": "Oil", "unit_type": "L"},
                    {"id": "p3", "name": "Sugar", "unit_type": "kg"},
                ]
            )
        elif name == "purchase_logs":
            tbl.select.return_value.eq.return_value.order.return_value.order.return_value.execute.return_value = SimpleNamespace(
                data=[
                    {
                        "purchase_date": "2026-12-01",
                        "product_id": "p1",
                        "vendor_name": "Mahavir",
                        "unit_cost_price": 120,
                        "previous_unit_price": 110,
                        "selling_price_per_unit": 135,
                        "price_trend": "hike",
                    },
                    {
                        "purchase_date": "2026-11-25",
                        "product_id": "p1",
                        "vendor_name": "Mahavir",
                        "unit_cost_price": 110,
                        "previous_unit_price": 110,
                        "selling_price_per_unit": 125,
                        "price_trend": "stable",
                    },
                    {
                        "purchase_date": "2026-12-01",
                        "product_id": "p2",
                        "vendor_name": "Shree",
                        "unit_cost_price": 100,
                        "previous_unit_price": 105,
                        "selling_price_per_unit": 115,
                        "price_trend": "drop",
                    },
                    {
                        "purchase_date": "2026-12-01",
                        "product_id": "p3",
                        "vendor_name": "ABC",
                        "unit_cost_price": 45,
                        "previous_unit_price": 45,
                        "selling_price_per_unit": 50,
                        "price_trend": "stable",
                    },
                ]
            )
        return tbl

    mock_client.table.side_effect = table_side_effect
    with patch("app.routers.metrics.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.metrics.get_supabase_client", return_value=mock_client):
        res = client.get("/metrics")
    assert res.status_code == 200
    assert "Price Change Summary" in res.text
    assert "Toor Dal" in res.text
    # 1 hike (p1), 1 drop (p2), 1 stable (p3; p1's older stable record must not inflate count)
    assert res.text.count(">1<") == 3


def test_metrics_passes_user_access_token_for_rls():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[])

    with patch("app.routers.metrics.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.metrics.get_supabase_client", return_value=mock_client) as mock_get_db:
        res = client.get("/metrics", cookies={"shopprice_access_token": "jwt-metrics-123"})
    assert res.status_code == 200
    mock_get_db.assert_called_once_with(use_service_role=False, access_token="jwt-metrics-123")


def test_metrics_htmx_partial_swap_and_vary_header():
    with patch("app.routers.metrics.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}):
        res_htmx = client.get("/metrics", headers={"HX-Request": "true"})
    assert res_htmx.status_code == 200
    assert "HX-Request" in (res_htmx.headers.get("vary") or "")
    assert 'id="metrics-results"' in res_htmx.text
    assert "<html" not in res_htmx.text.lower()
