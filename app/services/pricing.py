"""Core pricing, margin auto-adjustment, sub-unit, and trend calculation engine."""

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

CENT = Decimal("0.01")


def _round_currency(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _require_finite(value: Decimal, name: str) -> None:
    if not value.is_finite():
        raise ValueError(f"{name} must be a finite number")


def calculate_unit_cost(vendor_bulk_price: Decimal, quantity_per_bulk: Decimal) -> Decimal:
    """Compute cost per single unit of measurement from bulk purchase."""
    _require_finite(vendor_bulk_price, "vendor_bulk_price")
    _require_finite(quantity_per_bulk, "quantity_per_bulk")
    if vendor_bulk_price < 0:
        raise ValueError("vendor_bulk_price must be non-negative")
    if quantity_per_bulk <= 0:
        raise ValueError("quantity_per_bulk must be greater than zero")
    return _round_currency(vendor_bulk_price / quantity_per_bulk)


def calculate_selling_from_margin(unit_cost: Decimal, margin_percent: Decimal) -> Decimal:
    """Compute selling price per unit given unit cost and margin percentage."""
    _require_finite(unit_cost, "unit_cost")
    _require_finite(margin_percent, "margin_percent")
    if unit_cost < 0:
        raise ValueError("unit_cost must be non-negative")
    if margin_percent < Decimal(-100):
        raise ValueError("margin_percent must be at least -100")
    multiplier = Decimal(1) + (margin_percent / Decimal(100))
    return _round_currency(unit_cost * multiplier)


def calculate_margin_from_selling(unit_cost: Decimal, selling_price: Decimal) -> Decimal:
    """Compute margin percentage given unit cost and selling price."""
    _require_finite(unit_cost, "unit_cost")
    _require_finite(selling_price, "selling_price")
    if unit_cost <= 0:
        raise ValueError("unit_cost must be greater than zero to compute margin")
    if selling_price < 0:
        raise ValueError("selling_price must be non-negative")
    margin = ((selling_price - unit_cost) / unit_cost) * Decimal(100)
    return _round_currency(margin)


def calculate_sub_prices(
    selling_price_per_unit: Decimal, is_weight_based: bool = True
) -> dict[str, Decimal]:
    """Compute 500, 250, and 100 sub-unit prices rounded up to whole Rupees via math.ceil."""
    _require_finite(selling_price_per_unit, "selling_price_per_unit")
    if selling_price_per_unit < 0:
        raise ValueError("selling_price_per_unit must be non-negative")
    if not is_weight_based:
        return {}
    return {
        "500": Decimal(math.ceil(selling_price_per_unit * Decimal("0.50"))),
        "250": Decimal(math.ceil(selling_price_per_unit * Decimal("0.25"))),
        "100": Decimal(math.ceil(selling_price_per_unit * Decimal("0.10"))),
    }


def determine_price_trend(
    current_price: Decimal, previous_price: Decimal | None
) -> Literal["hike", "drop", "stable"]:
    """Compare current unit price against the last recorded price."""
    _require_finite(current_price, "current_price")
    if previous_price is None:
        return "stable"
    _require_finite(previous_price, "previous_price")
    if current_price > previous_price:
        return "hike"
    if current_price < previous_price:
        return "drop"
    return "stable"


def enrich_logs_with_previous(rows: list[dict]) -> list[dict]:
    """Attach previous_vendor_bulk_price and previous_margin_percent from prior product logs."""
    # Rows are ordered newest-first; walk in reverse (oldest-first) to track prior values.
    last_by_product: dict[str, dict] = {}
    enriched_reversed: list[dict] = []
    for row in reversed(rows):
        pid = str(row.get("product_id") or row.get("product_name") or "")
        prev = last_by_product.get(pid)
        enriched_reversed.append(
            {
                **row,
                "previous_vendor_bulk_price": prev.get("vendor_bulk_price") if prev else None,
                "previous_margin_percent": prev.get("margin_percent") if prev else None,
            }
        )
        if pid:
            last_by_product[pid] = row
    return list(reversed(enriched_reversed))
