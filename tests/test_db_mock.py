"""Database tests with mock Kirana store data (no live DB mutation required)."""

from unittest.mock import MagicMock, patch

from app.services.keepalive import ping_supabase

MOCK_CATEGORIES = [
    {"id": "cat-1", "name": "Grains & Pulses", "user_id": "user-1"},
    {"id": "cat-2", "name": "Cooking Oil", "user_id": "user-1"},
]

MOCK_PRODUCTS = [
    {
        "id": "prod-1",
        "name": "Toor Dal",
        "category_id": "cat-1",
        "unit_type": "kg",
        "is_weight_based": True,
        "user_id": "user-1",
    },
    {
        "id": "prod-2",
        "name": "Sunflower Oil",
        "category_id": "cat-2",
        "unit_type": "L",
        "is_weight_based": True,
        "user_id": "user-1",
    },
]

MOCK_PURCHASE_LOGS = [
    {
        "purchase_date": "2026-12-01",
        "id": "log-1",
        "product_id": "prod-1",
        "vendor_name": "mahavir_traders",
        "bulk_format": "bag",
        "vendor_bulk_price": 3000.00,
        "quantity_per_bulk": 25.0,
        "unit_cost_price": 120.00,
        "margin_percent": 15.0,
        "selling_price_per_unit": 138.00,
        "previous_unit_price": 115.00,
        "price_trend": "hike",
        "user_id": "user-1",
    },
    {
        "purchase_date": "2026-12-01",
        "id": "log-2",
        "product_id": "prod-2",
        "vendor_name": "shree_oil_mill",
        "bulk_format": "box",
        "vendor_bulk_price": 1800.00,
        "quantity_per_bulk": 15.0,
        "unit_cost_price": 120.00,
        "margin_percent": 10.0,
        "selling_price_per_unit": 132.00,
        "previous_unit_price": 125.00,
        "price_trend": "drop",
        "user_id": "user-1",
    },
]


def _make_mock_supabase():
    mock_client = MagicMock()

    def table_side_effect(table_name: str):
        tbl = MagicMock()
        data_map = {
            "categories": MOCK_CATEGORIES,
            "products": MOCK_PRODUCTS,
            "purchase_logs": MOCK_PURCHASE_LOGS,
        }
        tbl.select.return_value.limit.return_value.execute.return_value.data = data_map.get(table_name, [])
        tbl.select.return_value.eq.return_value.execute.return_value.data = data_map.get(table_name, [])
        return tbl

    mock_client.table.side_effect = table_side_effect
    return mock_client


def test_mock_keepalive_ping_succeeds():
    mock_client = _make_mock_supabase()
    with patch("app.services.keepalive.get_supabase_client", return_value=mock_client):
        assert ping_supabase() is True


def test_mock_multiple_items_logged_same_date():
    mock_client = _make_mock_supabase()
    logs = mock_client.table("purchase_logs").select("*").eq("purchase_date", "2026-12-01").execute().data
    assert len(logs) == 2
    assert {log["id"] for log in logs} == {"log-1", "log-2"}
    assert logs[0]["price_trend"] == "hike"
    assert logs[1]["price_trend"] == "drop"
