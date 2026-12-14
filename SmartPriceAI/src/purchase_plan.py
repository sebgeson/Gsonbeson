"""Plan separate orders from existing reviewed checkout evidence; no I/O."""
from datetime import datetime, timezone
from decimal import Decimal
import re

from src.checkout_validation import report


_AMOUNTS = ("goods_subtotal", "shipping", "fees", "total")


def _money(amount):
    return format(amount, ".2f")


def _values(offer):
    values = tuple(Decimal(offer[name]) for name in _AMOUNTS)
    if any(v > Decimal("1000000000") or v.quantize(Decimal("0.01")) != v for v in values):
        raise ValueError("An offered price is out of range or has sub-cent precision")
    return values


def plan_checkout_list(evidence_documents, *, now=None):
    """Use one verified checkout per article, with freight paid per order.

    This does not estimate combined carts. The plan is an optimum only among
    the current reviewed quotes supplied for each requested item.
    """
    if not isinstance(evidence_documents, (tuple, list)) or not 1 <= len(evidence_documents) <= 50:
        raise ValueError("Provide 1 to 50 checkout evidence files")
    checked_at = datetime.now(timezone.utc) if now is None else now
    common_scope = None
    article_ids = set()
    rows = []
    missing = []
    expiries = []
    totals = [Decimal(0), Decimal(0), Decimal(0), Decimal(0)]
    for document in evidence_documents:
        if not isinstance(document, dict) or not isinstance(document.get("case"), dict):
            raise ValueError("Invalid checkout evidence document")
        observations = document.get("observations")
        if not isinstance(observations, list) or not all(isinstance(row, dict) for row in observations):
            raise ValueError("Invalid checkout observations")
        checkout = report(document["case"], observations, now=checked_at)
        case = checkout["case"]
        scope = (case["currency"], "".join(case["postcode"].split()), case["delivery_method"].strip())
        if not re.fullmatch(r"[A-Z]{3}", scope[0]) or not re.fullmatch(r"[0-9]{5}", scope[1]):
            raise ValueError("Use an explicit currency and a Swedish five-digit postcode")
        if common_scope is None:
            common_scope = scope
        elif (scope[0], scope[1], scope[2].casefold()) != (
                common_scope[0], common_scope[1], common_scope[2].casefold()):
            raise ValueError("Checkout files must use the same currency, postcode and delivery method")
        product = case["product_id"]
        key = product.strip().casefold()
        if key in article_ids:
            raise ValueError("Duplicate article; use one checkout file per requested article")
        article_ids.add(key)
        if checkout["next_recheck_at"]:
            expiries.append(datetime.fromisoformat(checkout["next_recheck_at"]))
        eligible = checkout["offers"]
        for offer in eligible:
            _values(offer)
        row = dict(product_id=product, brand=case["brand"], quantity=case["quantity"],
                   verified_merchants=len(eligible), comparison_status=checkout["status"])
        if not eligible:
            row["offer"] = None
            row["outcomes"] = checkout["outcomes"]
            missing.append(product)
        else:
            best_total = min(Decimal(offer["total"]) for offer in eligible)
            tied = sorted((o for o in eligible if Decimal(o["total"]) == best_total),
                          key=lambda o: o["merchant"])
            offer = tied[0]
            values = _values(offer)
            totals = [a + b for a, b in zip(totals, values)]
            row["offer"] = {name: offer[name] for name in
                            ("merchant", "source_url", "goods_subtotal", "shipping", "fees", "total", "observed")}
            if len(tied) > 1:
                row["tied_merchants"] = [choice["merchant"] for choice in tied]
        rows.append(row)
    subtotal = None
    if len(missing) != len(rows):
        subtotal = dict(zip(("goods", "shipping", "fees", "total"), map(_money, totals)))
    return {
        "status": "incomplete" if missing else "complete",
        "pricing_model": "separate_orders_only",
        "currency": common_scope[0],
        "postcode": common_scope[1],
        "delivery_method": common_scope[2],
        "total": None if missing else subtotal["total"],
        "verified_subtotal": subtotal,
        "missing_articles": missing,
        "items": rows,
        "next_recheck_at": min(expiries).isoformat() if expiries else None,
    }
