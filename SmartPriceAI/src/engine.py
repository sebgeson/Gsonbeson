from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

@dataclass(frozen=True)
class Offer:
    product_id: str
    retailer: str
    price: Decimal
    shipping: Optional[Decimal]
    fees: Optional[Decimal]
    in_stock: bool
    compatible: bool
    verified: bool
    condition: str = "new"
    currency: str = "SEK"

    def total(self):
        if not (self.in_stock and self.compatible and self.verified):
            return None
        if self.currency != "SEK" or self.shipping is None or self.fees is None:
            return None
        values = (self.price, self.shipping, self.fees)
        if any(not v.is_finite() or v < 0 for v in values):
            return None
        total = sum(values)
        return total if total > 0 else None

def rank(offers, product_id, condition="new"):
    eligible = [(o, o.total()) for o in offers if o.product_id == product_id and o.condition == condition]
    eligible = [(o, t) for o, t in eligible if t is not None]
    eligible.sort(key=lambda pair: pair[1])
    if not eligible:
        return []
    best = eligible[0][1]
    return [(o, t, Decimal(100) * best / t) for o, t in eligible]
