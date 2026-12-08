"""Rank delivery options separately, retaining unknown totals."""
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Optional
from src.engine import Offer

@dataclass(frozen=True)
class Delivery:
    method: str
    shipping: Optional[Decimal]
    fees: Optional[Decimal]
    verified: bool

def delivery_totals(offer, options):
    results = []
    for option in options:
        candidate = replace(offer, shipping=option.shipping, fees=option.fees,
                            verified=offer.verified and option.verified)
        results.append((option.method, candidate.total()))
    return results

def rank_delivery(entries, product_id, method, condition="new"):
    rows = []
    for offer, options in entries:
        if offer.product_id != product_id or offer.condition != condition:
            continue
        for mode, total in delivery_totals(offer, options):
            if mode == method and total is not None:
                rows.append((offer.retailer, total))
    return sorted(rows, key=lambda row: row[1])
