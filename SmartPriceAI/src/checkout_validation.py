"""Validate explicitly reviewed checkout evidence; never fetch or place orders."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlsplit

from src.offer_extraction import amount

CHECKOUT_MAX_AGE = timedelta(hours=24)

_EVIDENCE_ORIGINS = {
    "isolated Edge checkout reading": "browser_checkout",
    "browser checkout reading": "browser_checkout",
    "manual checkout screenshot review": "reviewed_checkout_image",
}


def _timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("missing timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("missing time zone")
    return parsed.astimezone(timezone.utc)


def _host(url):
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port is not None:
        return None
    return (parsed.hostname or "").removeprefix("www.")



def _order_minimum_status(row, order_quantity):
    if "minimum_goods_total" not in row:
        return None
    try:
        minimum = Decimal(amount(row["minimum_goods_total"]))
        goods = Decimal(amount(row["price"])) * order_quantity
    except (TypeError, KeyError, ValueError):
        return "basket_minimum_unconfirmed"
    if goods < minimum:
        return "basket_below_minimum_goods_total"
    return None


def report(case, observations, *, now=None, max_age=CHECKOUT_MAX_AGE):
    """Single basket scope. Never select a winner from fewer than two merchants."""
    now = datetime.now(timezone.utc) if now is None else now
    if now.tzinfo is None or now.utcoffset() is None or max_age <= timedelta(0):
        raise ValueError("invalid freshness policy")
    expected = ("brand", "product_id", "quantity", "postcode", "delivery_method", "currency")
    scope = {k: case[k] for k in expected}
    if type(scope["quantity"]) is not int or scope["quantity"] < 1:
        raise ValueError("invalid case quantity")
    if any(not isinstance(scope[k], str) or not scope[k].strip() for k in expected if k != "quantity"):
        raise ValueError("invalid case scope")
    approved = frozenset(case["approved_hosts"])
    current = {}
    rejected_hosts = set()
    outcomes = []
    expiries = []
    for row in observations:
        source = row.get("source_url")
        reason = None
        pack_size = row.get("units_per_order_item", 1)
        order_quantity = row.get("order_quantity", row.get("quantity"))
        try:
            host = _host(source)
        except ValueError:
            host = None
        if host not in approved:
            reason = "unapproved_source"
        elif row.get("error"):
            reason = "fetch_blocked" if row["error"] == "bot_blocked" else "fetch_failed"
        elif (type(row.get("quantity")) is not int or
              any(row.get(k) != scope[k] for k in expected)):
            reason = "basket_or_product_mismatch"
        elif "settlement_currency" in row and row["settlement_currency"] != scope["currency"]:
            reason = "settlement_currency_unconfirmed_or_mismatch"
        elif (type(pack_size) is not int or pack_size < 1 or
              type(order_quantity) is not int or order_quantity < 1 or
              ("order_quantity" in row and "units_per_order_item" not in row) or
              pack_size * order_quantity != scope["quantity"]):
            # A checkout quantity counts sellable units, not necessarily pieces.
            reason = "pack_quantity_unconfirmed_or_mismatch"
        elif minimum_reason := _order_minimum_status(row, order_quantity):
            reason = minimum_reason
        elif row.get("checkout_reviewed") is not True:
            reason = "checkout_not_reviewed"
        elif row.get("stock") != "in_stock":
            reason = "stock_unconfirmed"
        elif type(row.get("min_order_quantity")) is not int or not 1 <= row["min_order_quantity"] <= order_quantity:
            reason = "minimum_order_unknown_or_exceeds_quantity"
        elif row.get("vat_included") is not True:
            reason = "vat_unconfirmed"
        else:
            try:
                observed = _timestamp(row.get("observed"))
                if not timedelta(0) <= now - observed <= max_age:
                    reason = "stale_or_future"
            except ValueError:
                reason = "timestamp_unconfirmed"
        if reason is None:
            try:
                unit, shipping, fees, total = (
                    Decimal(amount(row[k])) for k in ("price", "shipping", "fees", "total")
                )
                if unit * order_quantity + shipping + fees != total:
                    reason = "subtotal_does_not_match_checkout"
            except (TypeError, KeyError, ValueError):
                reason = "price_shipping_or_fees_unconfirmed"
        if reason is not None:
            outcomes.append({"merchant": host if host in approved else None, "status": reason})
            continue
        expiries.append(observed + max_age)
        if host in current:
            rejected_hosts.add(host)
        current[host] = dict(scope, merchant=host, source_url=source,
                             observed=observed.isoformat(), price=str(unit / pack_size) if pack_size != 1 else str(unit),
                             order_quantity=order_quantity, units_per_order_item=pack_size,
                             order_unit_price=str(unit), goods_subtotal=str(unit * order_quantity), shipping=str(shipping),
                             fees=str(fees), total=str(total), stock="in_stock",
                             vat_included=True, identity_match={"matched": True}, verified=True)
        evidence = row.get("evidence")
        if isinstance(evidence, str) and evidence in _EVIDENCE_ORIGINS:
            current[host]["evidence_origin"] = _EVIDENCE_ORIGINS[evidence]
        outcomes.append({"merchant": host, "status": "verified_checkout"})
    unique = [r for h, r in current.items() if h not in rejected_hosts]
    rows = sorted(unique, key=lambda row: (Decimal(row["total"]), row["merchant"]))
    winner = None
    if len(rows) < 2:
        status = "insufficient_verified_merchants"
    elif Decimal(rows[0]["total"]) == Decimal(rows[1]["total"]):
        status = "tie"
    else:
        status, winner = "compared", rows[0]
    return {"case": scope, "status": status, "winner": winner, "offers": rows,
            "outcomes": outcomes, "duplicate_merchants": sorted(rejected_hosts),
            "next_recheck_at": min(expiries).isoformat() if expiries else None}
