"""Presentation boundary for verified offers; no network access."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation

def _scope(offer):
    fields = ("quantity", "postcode", "delivery_method")
    quantity, postcode, method = (str(offer.get(key) or "").strip().casefold() for key in fields)
    return quantity, postcode.replace(" ", ""), method


def results(offers, *, currency, query="", scope=None):
    rows=[]
    scopes_by_product = defaultdict(set)
    for offer in offers:
        identity=offer.get("identity_match")
        if offer.get("verified") is not True or not isinstance(identity,dict) or identity.get("matched") is not True:
            continue
        if offer.get("currency")!=currency or offer.get("stock")=="out_of_stock":
            continue
        try:
            total=Decimal(str(offer.get("total")))
        except InvalidOperation:
            continue
        if not total.is_finite() or total<0:
            continue
        if query.casefold() not in str(offer.get("product_id","")).casefold():
            continue
        product = str(offer.get("product_id", "")).casefold()
        offer_scope = _scope(offer)
        if scope is not None and offer_scope != scope:
            continue
        scopes_by_product[product].add(offer_scope)
        # Legacy, entirely unscoped datasets remain supported. An incomplete
        # scoped row is never eligible for a delivered-price comparison.
        if any(offer_scope) and not all(offer_scope):
            continue
        rows.append((total, product, dict(offer)))
    return [
        row for _, product, row in sorted(rows, key=lambda pair: pair[0])
        if len(scopes_by_product[product]) == 1
    ]



def preliminary_results(offers, *, currency, query="", scope=None):
    """Show an exact-match price without implying a verified delivered total."""
    rows = []
    for offer in offers:
        identity = offer.get("identity_match")
        if not isinstance(identity, dict) or identity.get("matched") is not True:
            continue
        if offer.get("currency") != currency or offer.get("stock") == "out_of_stock":
            continue
        if scope is not None and _scope(offer) != scope:
            continue
        if offer.get("total") is not None or query.casefold() not in str(offer.get("product_id", "")).casefold():
            continue
        if offer.get("vat_included") is not True or not offer.get("source_url") or not offer.get("observed"):
            continue
        try:
            price = Decimal(str(offer.get("price")))
        except InvalidOperation:
            continue
        if not price.is_finite() or price < 0:
            continue
        rows.append(dict(offer))
    return rows
