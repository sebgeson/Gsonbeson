from dataclasses import dataclass
from decimal import Decimal
from src.engine import Offer
from src.offer_identity import OfferIdentity
from src.delivery import Delivery, delivery_totals
from src.scoring import weighted_score

@dataclass(frozen=True)
class Listing:
    identity: OfferIdentity
    offer: Offer
    deliveries: tuple[Delivery, ...]

    def __post_init__(self):
        if (self.identity.retailer,self.identity.product_id) != (self.offer.retailer,self.offer.product_id):
            raise ValueError("Listing identity mismatch")

def compare_market(listings, product_id, method, assessments, condition="new"):
    rows = []
    seen = set()
    for listing in listings:
        if listing.identity in seen:
            raise ValueError("Duplicate listing; resolve observations first")
        seen.add(listing.identity)
        if listing.offer.product_id != product_id or listing.offer.condition != condition:
            continue
        totals = [total for mode,total in delivery_totals(listing.offer,listing.deliveries)
                  if mode == method and total is not None]
        if totals:
            rows.append({"identity":listing.identity,"total_sek":min(totals)})
    rows.sort(key=lambda r:r["total_sek"])
    for row in rows:
        scores = dict(assessments.get(row["identity"],{}))
        scores["price"] = Decimal(100)*rows[0]["total_sek"]/row["total_sek"]
        row["weighted_score"] = weighted_score(scores)
    return {"by_price":rows,"by_value":sorted(
        (r for r in rows if r["weighted_score"] is not None),
        key=lambda r:(-r["weighted_score"],r["total_sek"]))}
