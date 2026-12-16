"""Convert this fixed OSRAM browser benchmark to checkout evidence; no network I/O."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path

CASE = {
    "brand": "OSRAM", "product_id": "7506", "quantity": 2, "postcode": "12345",
    "delivery_method": "PostNord bemannat ombud", "currency": "SEK",
    "approved_hosts": ["mekanika.se", "oljemagasinet.se"],
}
SHOPS = {
    "mekanika.se": ("GL-7506", "https://www.mekanika.se/produkt/glodlampa-p21w/gl-7506", 1, None),
    "oljemagasinet.se": ("OSR-750602B", "https://www.oljemagasinet.se/produkt/osram-original-p21w-2-pack",
                        2, "Fiktivt provombud"),
}


def _utc(value):
    if not isinstance(value, str) or not value.endswith("Z") or "T" not in value:
        raise ValueError("UTC timestamp required")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _amount(value):
    if type(value) not in (int, float):
        raise ValueError("Amount must be numeric")
    n = Decimal(str(value))
    if not n.is_finite() or not 0 <= n <= 10000 or n.as_tuple().exponent < -2:
        raise ValueError("Invalid benchmark amount")
    return n


def _capture_context(data):
    profile = data.get("browser_profile_isolation_verified")
    empty = data.get("started_from_empty_test_carts")
    corrections = data.get("manual_corrections_during_run")
    if any(v is not None and type(v) is not bool for v in (profile, empty)):
        raise ValueError("Invalid browser profile or starting cart evidence")
    if corrections is not None and (type(corrections) is not int or corrections < 0):
        raise ValueError("Invalid manual correction count")
    return {
        "browser_profile_isolation_reported": profile,
        "started_from_empty_test_carts": empty,
        "manual_corrections_during_run": corrections,
        "isolated_cold_start_reported": profile is True and empty is True and corrections == 0,
    }


def import_capture(data, *, reviewed=False, require_cold_start=False, now=None, case=CASE, shops=SHOPS):
    """Review is explicit; unattended imports are never promoted to verified offers."""
    now = datetime.now(timezone.utc) if now is None else now
    if type(reviewed) is not bool or type(require_cold_start) is not bool or not isinstance(data, dict):
        raise ValueError("Invalid import")
    start = _utc(data.get("start"))
    if now.tzinfo is None or not timedelta(0) <= now - start <= timedelta(hours=24):
        raise ValueError("Capture is stale or in the future")
    context = _capture_context(data)
    if require_cold_start and not context["isolated_cold_start_reported"]:
        raise ValueError("Cold start requires a confirmed isolated profile, empty carts and zero manual corrections")
    if require_cold_start and not reviewed:
        raise ValueError("Cold start evidence must be explicitly reviewed")
    rows = data.get("results")
    if not isinstance(rows, list) or len(rows) != len(shops):
        raise ValueError("Expected one observation from each benchmark shop")
    seen, observations = set(), []
    for row in rows:
        shop = row.get("merchant") if isinstance(row, dict) else None
        if not isinstance(shop, str) or shop not in shops or shop in seen:
            raise ValueError("Unknown, failed or duplicate observation")
        seen.add(shop)
        sku, source, pack, point = shops[shop]
        if (type(row.get("physical")) is not int or row["physical"] != 2 or
                type(row.get("orderQuantity")) is not int or row["orderQuantity"] != 2 // pack or
                row.get("postcode") != case["postcode"] or row.get("delivery") != "PostNord Service Point" or
                row.get("point") != point or row.get("currency") != "SEK" or row.get("sku") != sku or
                row.get("vat_included") is not True or row.get("stock") != "in_stock"):
            raise ValueError(f"{shop}: wrong or unconfirmed basket, currency or delivery")
        observed = _utc(row.get("observed"))
        if not start <= observed <= min(now, start + timedelta(minutes=5)):
            raise ValueError(f"{shop}: timestamp cannot belong to this run")
        goods, shipping, total = (_amount(row.get(k)) for k in ("goods", "shipping", "total"))
        unit_price = goods / row["orderQuantity"]
        if goods + shipping != total or unit_price.as_tuple().exponent < -2:
            raise ValueError(f"{shop}: unaccounted charges or invalid unit amount")
        observations.append({
            **{k: case[k] for k in case if k != "approved_hosts"},
            "source_url": source, "merchant_sku": sku, "pickup_point": point,
            "units_per_order_item": pack, "order_quantity": row["orderQuantity"],
            "min_order_quantity": row["orderQuantity"], "stock": row["stock"], "vat_included": True,
            "price": f"{unit_price:.2f}", "shipping": f"{shipping:.2f}", "fees": "0.00", "total": f"{total:.2f}",
            "observed": row["observed"], "checkout_reviewed": reviewed,
        })
    return {"case": dict(case), "observations": observations, "capture_context": context}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--reviewed", action="store_true", help="Only after reviewing both source checkouts")
    parser.add_argument("--require-cold-start", action="store_true",
                        help="Require a reviewed capture from an isolated profile, empty carts and no manual corrections")
    args = parser.parse_args()
    try:
        evidence = import_capture(json.loads(args.capture.read_text(encoding="utf-8")), reviewed=args.reviewed,
                                  require_cold_start=args.require_cold_start)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(evidence, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
