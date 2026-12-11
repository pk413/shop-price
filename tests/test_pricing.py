"""Unit tests for Issue #3: pricing, margin, sub-units, and trend engine."""

from decimal import Decimal

import pytest

from app.services.pricing import (
    calculate_margin_from_selling,
    calculate_selling_from_margin,
    calculate_sub_prices,
    calculate_unit_cost,
    determine_price_trend,
    enrich_logs_with_previous,
)


def test_calculate_unit_cost():
    assert calculate_unit_cost(Decimal("3000.00"), Decimal(25)) == Decimal("120.00")
    with pytest.raises(ValueError):
        calculate_unit_cost(Decimal(100), Decimal(0))


def test_bidirectional_margin_and_selling_price():
    unit_cost = Decimal("120.00")
    selling = calculate_selling_from_margin(unit_cost, Decimal(15))
    assert selling == Decimal("138.00")
    margin = calculate_margin_from_selling(unit_cost, selling)
    assert margin == Decimal("15.00")


def test_calculate_sub_prices_weight_and_non_weight():
    sub = calculate_sub_prices(Decimal("140.00"), is_weight_based=True)
    assert sub == {
        "500": Decimal("70.00"),
        "250": Decimal("35.00"),
        "100": Decimal("14.00"),
    }
    assert calculate_sub_prices(Decimal("140.00"), is_weight_based=False) == {}

    # Fractional sub-unit prices must round UP using math.ceil to whole Rupees
    sub_ceil = calculate_sub_prices(Decimal("137.00"), is_weight_based=True)
    assert sub_ceil == {
        "500": Decimal(69),
        "250": Decimal(35),
        "100": Decimal(14),
    }


def test_determine_price_trend():
    assert determine_price_trend(Decimal("120.00"), None) == "stable"
    assert determine_price_trend(Decimal("125.00"), Decimal("120.00")) == "hike"
    assert determine_price_trend(Decimal("115.00"), Decimal("120.00")) == "drop"
    assert determine_price_trend(Decimal("120.00"), Decimal("120.00")) == "stable"


def test_pricing_validation_edge_cases():
    with pytest.raises(ValueError):
        calculate_unit_cost(Decimal(100), Decimal("Infinity"))
    with pytest.raises(ValueError):
        calculate_unit_cost(Decimal("NaN"), Decimal(10))
    with pytest.raises(ValueError):
        calculate_selling_from_margin(Decimal(100), Decimal(-101))
    assert calculate_selling_from_margin(Decimal(100), Decimal(-100)) == Decimal("0.00")
    with pytest.raises(ValueError):
        calculate_sub_prices(Decimal(-10), is_weight_based=True)


def test_enrich_logs_with_previous():
    rows = [
        {"product_id": "p1", "vendor_bulk_price": "1200", "margin_percent": 15.0},
        {"product_id": "p1", "vendor_bulk_price": "1000", "margin_percent": 12.0},
    ]
    enriched = enrich_logs_with_previous(rows)
    assert enriched[0]["previous_vendor_bulk_price"] == "1000"
    assert enriched[0]["previous_margin_percent"] == 12.0
    assert enriched[1]["previous_vendor_bulk_price"] is None
    assert enriched[1]["previous_margin_percent"] is None
