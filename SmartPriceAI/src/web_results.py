"""Presentation boundary for verified offers; no network access."""
from decimal import Decimal, InvalidOperation

def results(offers, *, currency, query=""):
    rows=[]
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
        rows.append((total,dict(offer)))
    return [row for _,row in sorted(rows,key=lambda pair:pair[0])]
