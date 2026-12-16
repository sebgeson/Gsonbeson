"""Compare explicitly reviewed whole-cart quotes with independent orders."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re
from urllib.parse import urlsplit

from src.checkout_validation import CHECKOUT_MAX_AGE
from src.purchase_plan import plan_checkout_list


@dataclass(frozen=True)
class ReviewedCart:
    source_url: str
    observed: str
    postcode: str
    delivery_method: str
    currency: str
    items: str
    goods: str
    shipping: str
    fees: str
    total: str
    evidence_origin: str | None = None


def _merchant(source):
    try:
        p = urlsplit(source)
        if p.scheme != "https" or not p.hostname or p.username or p.password or p.port is not None:
            return None
        # A session or tracking link is not necessary to document a quote.
        if p.query or p.fragment:
            return None
        return p.hostname.removeprefix("www.")
    except (TypeError, ValueError):
        return None


def _cart_items(spec):
    parts = spec.split(",")
    if not 1 <= len(parts) <= 50:
        raise ValueError("invalid cart items")
    items = {}
    for value in parts:
        article, separator, quantity = value.strip().rpartition("=")
        article = article.strip().casefold()
        if not separator or not article or article in items or not re.fullmatch(r"[1-9][0-9]{0,3}", quantity):
            raise ValueError("invalid cart items")
        items[article] = int(quantity)
    return items


def _timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("invalid observation time")
    observed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if observed.tzinfo is None or observed.utcoffset() is None:
        raise ValueError("missing observation time zone")
    return observed.astimezone(timezone.utc)


def _cost(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value):
        raise ValueError("invalid money")
    return Decimal(value)


def compare_checkout_options(evidence_documents, reviewed_carts, *, now=None):
    """Minimum across the supplied complete quotes; no guessed cart combinations."""
    if not isinstance(reviewed_carts, (list, tuple)) or len(reviewed_carts) > 50:
        raise ValueError("provide up to 50 reviewed carts")
    checked_at = datetime.now(timezone.utc) if now is None else now
    separate = plan_checkout_list(evidence_documents, now=checked_at)
    expected_items = {row["product_id"].strip().casefold(): row["quantity"] for row in separate["items"]}
    allowed = set.intersection(*(set(d["case"]["approved_hosts"]) for d in evidence_documents))
    accepted = []
    rejected = []
    expiries = []
    if separate["next_recheck_at"]:
        expiries.append(_timestamp(separate["next_recheck_at"]))
    for quote in reviewed_carts:
        if not isinstance(quote, ReviewedCart):
            raise ValueError("invalid reviewed cart")
        merchant = _merchant(quote.source_url)
        if not merchant or merchant not in allowed:
            rejected.append({"merchant": None, "reason": "unapproved_source"})
            continue
        def reject(reason):
            rejected.append({"merchant": merchant, "reason": reason})
        if (quote.currency != separate["currency"] or
            "".join(quote.postcode.split()) != separate["postcode"] or
            quote.delivery_method.strip().casefold() != separate["delivery_method"].casefold()):
            reject("delivery_scope_mismatch")
            continue
        try:
            actual = _cart_items(quote.items)
        except (AttributeError, ValueError):
            reject("invalid_cart_items")
            continue
        if actual != expected_items:
            reject("basket_mismatch")
            continue
        try:
            observed = _timestamp(quote.observed)
        except (TypeError, ValueError):
            reject("timestamp_unconfirmed")
            continue
        if not timedelta(0) <= checked_at - observed <= CHECKOUT_MAX_AGE:
            reject("stale_or_future")
            continue
        try:
            goods, freight, fees, total = map(_cost, (quote.goods, quote.shipping, quote.fees, quote.total))
        except ValueError:
            reject("price_shipping_or_fees_unconfirmed")
            continue
        if goods + freight + fees != total:
            reject("subtotal_does_not_match_checkout")
            continue
        expiries.append(observed + CHECKOUT_MAX_AGE)
        accepted.append({"kind": "combined_cart", "merchant": merchant, "source_url": quote.source_url,
                         "observed": observed.isoformat(), "goods": format(goods, ".2f"),
                         "shipping": format(freight, ".2f"), "fees": format(fees, ".2f"),
                         "total": format(total, ".2f")})
        if quote.evidence_origin in ("manual_checkout_review", "reviewed_browser_capture"):
            accepted[-1]["evidence_origin"] = quote.evidence_origin
    counts = {}
    for option in accepted:
        seller = option["merchant"]
        counts[seller] = counts.get(seller, 0) + 1
    for seller in sorted(k for k, count in counts.items() if count > 1):
        rejected.append({"merchant": seller, "reason": "duplicate_combined_quote"})
    options = [option for option in accepted if counts[option["merchant"]] == 1]
    if separate["total"] is not None:
        options.append({"kind": "separate_orders", **separate["verified_subtotal"]})
    options.sort(key=lambda o: (Decimal(o["total"]), o["kind"], o.get("merchant", "")))
    best = [option for option in options if option["total"] == options[0]["total"]]
    if len(best) > 1:
        status = "tie"
    elif len(options) > 1:
        status = "compared"
    elif options:
        status = "only_complete_option"
    else:
        status = "incomplete"
    saving = None
    if len(best) == 1 and best[0]["kind"] == "combined_cart" and separate["total"] is not None:
        saving = format(Decimal(separate["total"]) - Decimal(best[0]["total"]), ".2f")
    gap = format(Decimal(options[1]["total"]) - Decimal(options[0]["total"]), ".2f") if status == "compared" else None
    return {"status": status, "currency": separate["currency"], "postcode": separate["postcode"],
            "delivery_method": separate["delivery_method"], "separate_orders": separate,
            "options": options, "best_options": best, "saving_vs_separate_orders": saving,
            "gap_to_next_option": gap, "excluded_combined_carts": rejected,
            "checked_at": checked_at.astimezone(timezone.utc).isoformat(),
            "next_recheck_at": min(expiries).isoformat() if expiries else None}
