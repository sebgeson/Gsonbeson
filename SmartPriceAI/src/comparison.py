"""Combine verified total-price ranking with documented criterion scores."""
from src.engine import rank
from src.scoring import weighted_score

def compare(offers, product_id, assessments, condition="new"):
    results = []
    for offer, total, price_score in rank(offers, product_id, condition):
        # Assessments are supplied by the caller, keyed by retailer.
        scores = dict(assessments.get(offer.retailer, {}))
        scores["price"] = price_score
        results.append({"offer": offer, "total_sek": total,
                        "price_score": price_score,
                        "weighted_score": weighted_score(scores)})
    return {"by_price": results,
            "by_value": sorted(
                (r for r in results if r["weighted_score"] is not None),
                key=lambda r: (-r["weighted_score"], r["total_sek"]))}
