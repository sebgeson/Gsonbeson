"""Price a fixed sample from public catalogs and published tariffs, never a checkout."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import re

_COUNTS = {"7506": 2, "5007": 2}
_PRODUCTS = {
    "mekanika.se": {
        "7506": ("https://www.mekanika.se/produkt/glodlampa-p21w/gl-7506", 1),
        "5007": ("https://www.mekanika.se/produkt/glodlampa-r5w/gl-5007", 1),
    },
    "oljemagasinet.se": {
        "7506": ("https://www.oljemagasinet.se/produkt/osram-original-p21w-2-pack", 2),
        "5007": ("https://www.oljemagasinet.se/produkt/osram-original-r5w-2-pack", 2),
    },
}
_SHIPPING = {
    "mekanika.se": ("https://www.mekanika.se/support", "checkout_only"),
    "oljemagasinet.se": ("https://www.oljemagasinet.se/leveranser", "published_pickup_tariff"),
}
_FIELDS = {"reviewed_at", "currency", "items", "merchants"}
_DELIVERY = "PostNord bemannat ombud"
_MAX_AGE = timedelta(hours=24)


def _cost(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{2})?", value):
        raise ValueError("Invalid catalog amount")
    return Decimal(value)


def _timestamp(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Missing review time")
    time = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if time.tzinfo is None or time.utcoffset() is None:
        raise ValueError("Missing time zone")
    return time.astimezone(timezone.utc)


def estimate(snapshot, *, now=None):
    """Fixed scope; estimates never form a recommendation or a verified cart."""
    if (not isinstance(snapshot, dict) or set(snapshot) != _FIELDS or snapshot["currency"] != "SEK"
        or not isinstance(snapshot["items"], dict) or any(type(v) is not int for v in snapshot["items"].values())
        or snapshot["items"] != _COUNTS):
        raise ValueError("Invalid catalog scope")
    checked = datetime.now(timezone.utc) if now is None else now
    if checked.tzinfo is None or checked.utcoffset() is None:
        raise ValueError("Invalid check time")
    reviewed = _timestamp(snapshot["reviewed_at"])
    fresh = timedelta(0) <= checked - reviewed <= _MAX_AGE
    merchants = snapshot["merchants"]
    if not isinstance(merchants, dict) or merchants.keys() != _PRODUCTS.keys():
        raise ValueError("Wrong merchants")
    rows = []
    for merchant, products in _PRODUCTS.items():
        data = merchants[merchant]
        if not isinstance(data, dict) or set(data) != {"lines", "shipping"}:
            raise ValueError("Unknown merchant fields")
        lines, shipping = data["lines"], data["shipping"]
        if not isinstance(lines, dict) or lines.keys() != products.keys():
            raise ValueError("Wrong catalog articles")
        goods, sources = Decimal(0), []
        for article, (url, units) in products.items():
            row = lines[article]
            if (not isinstance(row, dict) or set(row) != {"url", "pack", "price"}
                or row["url"] != url or type(row["pack"]) is not int or row["pack"] != units):
                raise ValueError("Wrong product source or pack")
            goods += _cost(row["price"]) * (_COUNTS[article] // units)
            sources.append(url)
        ship_url, kind = _SHIPPING[merchant]
        if (not isinstance(shipping, dict) or set(shipping) != {"url", "basis", "amount", "service"}
            or shipping["url"] != ship_url or shipping["basis"] != kind or shipping["service"] != _DELIVERY):
            raise ValueError("Wrong shipping source or service")
        if kind == "checkout_only":
            if shipping["amount"] is not None:
                raise ValueError("Checkout-only shipping must be unknown")
            freight = None
        else:
            freight = _cost(shipping["amount"])
        rows.append({
            "merchant": merchant, "shipping_basis": kind, "product_sources": sources, "shipping_source": ship_url,
            "goods": format(goods, ".2f") if fresh else None,
            "published_shipping": format(freight, ".2f") if fresh and freight is not None else None,
            "estimate_before_any_extra_fees": format(goods + freight, ".2f") if fresh and freight is not None else None,
        })
    return {"mode": "public_catalog_estimate", "status": "estimate" if fresh else "not_current",
            "rankable": False, "checkout_verified": False, "destination_verified": False,
            "currency": "SEK", "delivery_assumption": _DELIVERY,
            "reviewed_at": reviewed.isoformat(), "expires_at": (reviewed + _MAX_AGE).isoformat(),
            "items": dict(_COUNTS), "merchants": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="local catalog JSON; fictional example: "
                        "examples/synthetic/public-catalog-budget.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.snapshot.is_file():
            raise ValueError("Expected local catalog file")
        with args.snapshot.open("rb") as f:
            data = f.read(1_048_577)
        if len(data) > 1_048_576:
            raise ValueError("Oversized catalog file")
        result = estimate(json.loads(data))
    except (OSError, ValueError, TypeError, ArithmeticError):
        parser.exit(1, "Could not read the public catalog estimate.\n")
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        print("Förkalkyl från publika priser. Ingen verifierad kassa eller rangordning.")
        print("2 × OSRAM 7506 + 2 × OSRAM 5007. Antagen leverans: PostNord-ombud.")
        if result["status"] != "estimate":
            print("Underlaget är inte aktuellt. Inga belopp visas.")
        else:
            for row in result["merchants"]:
                quote = row["estimate_before_any_extra_fees"]
                print(f"{row['merchant']}: varor {row['goods']} kr; " +
                      (f"publicerad frakt {row['published_shipping']} kr; cirka {quote} kr före eventuella avgifter."
                       if quote is not None else "frakt visas först i kassan; ingen totalsumma."))
        print("Underlag granskat " + result["reviewed_at"])
    return 0 if result["status"] == "estimate" else 2


if __name__ == "__main__":
    raise SystemExit(main())
