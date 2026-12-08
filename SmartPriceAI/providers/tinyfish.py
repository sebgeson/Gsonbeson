"""Normalize manually verified TinyFish observations; no network credentials."""
from decimal import Decimal
from src.engine import Offer

def normalize(row, expected_id):
    def money(key):
        value = row.get(key)
        return None if value is None else Decimal(str(value))
    return Offer(
        product_id=row.get("product_id", ""),
        retailer=row["retailer"],
        price=money("price") if row.get("price") is not None else Decimal("NaN"),
        shipping=money("shipping"),
        fees=money("fees"),
        in_stock=row.get("in_stock") is True,
        compatible=row.get("product_id") == expected_id and row.get("compatible") is True,
        verified=row.get("direct_verified") is True and row.get("vat_included") is True,
        condition=row.get("condition", "unknown"),
        currency=row.get("currency", "unknown"),
    )
