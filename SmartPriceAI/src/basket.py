from itertools import product
from decimal import Decimal

def cheapest_basket(options, shipping_quote):
    """Options: mapping product ID to verified Offer alternatives, one unit each.
    shipping_quote(retailer, tuple_of_offers) returns Decimal or None.
    Unknown basket shipping excludes that combination.
    """
    if not options:
        return None
    groups = [[o for o in offers if o.product_id == pid and o.in_stock
               and o.compatible and o.verified and o.currency == "SEK"
               and o.condition == "new" and o.fees is not None
               and all(v.is_finite() and v >= 0 for v in (o.price, o.fees))
               and o.price > 0] for pid, offers in options.items()]
    best = None
    for combo in product(*groups):
        stores = {}
        for offer in combo:
            stores.setdefault(offer.retailer, []).append(offer)
        quotes = [shipping_quote(store, tuple(items)) for store, items in stores.items()]
        if any(q is None or not q.is_finite() or q < 0 for q in quotes):
            continue
        total = sum((o.price + o.fees for o in combo), Decimal(0)) + sum(quotes, Decimal(0))
        if best is None or total < best[0]:
            best = (total, combo)
    return best
