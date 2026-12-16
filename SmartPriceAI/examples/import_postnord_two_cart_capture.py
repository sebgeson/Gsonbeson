"""Import the fixed two-article browser replay, never acquire or place an order."""
import argparse
from dataclasses import asdict
from decimal import Decimal
import json
from pathlib import Path
import re

from src.combined_checkout import ReviewedCart, compare_checkout_options

_MEKANIKA = "https://www.mekanika.se/kassa"
_OLJEMAGASINET = "https://www.oljemagasinet.se/kassa"
_EXPECTED = {"7506": 2, "5007": 2}
_FIELDS = {"url", "observed", "postcode", "delivery", "goods", "shipping", "total", "lines"}


def _sek(text):
    if not isinstance(text, str):
        raise ValueError("Missing amount")
    m = re.fullmatch(r"([0-9]{1,6}(?:[.,][0-9]{2})?)\s+kr", text.strip())
    if not m:
        raise ValueError("Unknown or ambiguous Swedish amount")
    return Decimal(m[1].replace(",", "."))


def _mekanika_basket(lines):
    if len(lines) != 2:
        raise ValueError("Expected both and only the two known Mekanika cart lines")
    items, subtotal = {}, Decimal(0)
    for line in lines:
        # Limit the retained text to the two known cart rows and their rendered labels.
        m = re.fullmatch(
            r'- row "Glödlampa (P21W|R5W) - (GL-(7506|5007)) Glödlampa \1 \2 I lager '
            r'([1-9][0-9]{0,2}) ([0-9.,]+ kr) ([0-9.,]+ kr) Uppdatera Ta bort":',
            line,
        )
        if (not m or m[3] in items or
                {"7506": "P21W", "5007": "R5W"}[m[3]] != m[1]):
            raise ValueError("Unknown, duplicated or unavailable Mekanika article")
        quantity = int(m[4])
        unit, total = _sek(m[5]), _sek(m[6])
        if quantity * unit != total:
            raise ValueError("Mekanika line total does not match the physical quantity")
        items[m[3]] = quantity
        subtotal += total
    return items, subtotal


def _oljemagasinet_basket(lines):
    if len(lines) != 4:
        raise ValueError("Expected both and only the two known Oljemagasinet packs")
    items = {}
    item_ids = {"P21W": "7506", "R5W": "5007"}
    for label, amount in zip(lines[::2], lines[1::2]):
        item = re.fullmatch(r'- button "Ta bort Osram Original (P21W|R5W) 2-pack":', label)
        qty = re.fullmatch(r'- spinbutton "Kvantitet": "([1-9][0-9]{0,2})"', amount)
        if not item or not qty or item_ids[item[1]] in items:
            raise ValueError("Unknown or duplicated Oljemagasinet pack or quantity")
        items[item_ids[item[1]]] = 2 * int(qty[1])
    return items, None


_VARIANTS = {
    _MEKANIKA: ("mekanika.se", _mekanika_basket),
    _OLJEMAGASINET: ("oljemagasinet.se", _oljemagasinet_basket),
}
_FAILURES = frozenset({"checkout_unavailable", "shipping_unconfirmed", "capture_timeout",
                       "access_blocked", "empty_cart", "checkout_unconfirmed"})


def read_capture(raw, *, allow_partial=False, expected_postcode="12345"):
    """Read only fixed checkout evidence or a bounded, typed failure marker."""
    if not isinstance(expected_postcode, str) or not re.fullmatch(r"[0-9]{5}", expected_postcode):
        raise ValueError("Invalid expected postcode")
    if not isinstance(raw, list) or not (0 if allow_partial else 2) <= len(raw) <= 2:
        raise ValueError("Expected two captured checkout summaries")
    carts, failures, seen = [], {}, set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("Unexpected capture fields")
        site = entry.get("url")
        if not isinstance(site, str) or site not in _VARIANTS or site in seen:
            raise ValueError("Unexpected or duplicate checkout source")
        seen.add(site)
        merchant, parse_lines = _VARIANTS[site]
        if allow_partial and set(entry) == {"url", "failure"}:
            reason = entry["failure"]
            if not isinstance(reason, str) or reason not in _FAILURES:
                raise ValueError("Unknown capture failure marker")
            failures[merchant] = reason
            continue
        if set(entry) != _FIELDS:
            raise ValueError("Unexpected capture fields")
        if not isinstance(entry["postcode"], str) or entry["postcode"].replace(" ", "") != expected_postcode:
            raise ValueError("Unexpected checkout postcode")
        if entry["delivery"] != "PostNord Service Point":
            raise ValueError("The selected delivery method is not PostNord Service Point")
        if not isinstance(entry["observed"], str):
            raise ValueError("Missing observation time")
        lines = entry["lines"]
        if not isinstance(lines, list) or any(not isinstance(s, str) or len(s) > 400 for s in lines):
            raise ValueError("Invalid visible checkout rows")
        items, goods_from_lines = parse_lines(lines)
        if items != _EXPECTED:
            raise ValueError("The physical cart quantities differ from the benchmark")
        goods, shipping, total = map(_sek, (entry["goods"], entry["shipping"], entry["total"]))
        if goods_from_lines is not None and goods_from_lines != goods:
            raise ValueError("Mekanikas varurader stämmer inte med varusumman")
        if goods + shipping != total:
            raise ValueError("The capture contains an unclassified charge")
        carts.append(ReviewedCart(
            site, entry["observed"], expected_postcode, "PostNord bemannat ombud", "SEK",
            ",".join(f"{sku}={qty}" for sku, qty in sorted(items.items())),
            format(goods, ".2f"), format(shipping, ".2f"), "0.00", format(total, ".2f"),
            evidence_origin="reviewed_browser_capture",
        ))
    for site, (merchant, _) in _VARIANTS.items():
        if site not in seen:
            failures[merchant] = "capture_missing"
    return carts, failures


def read_carts(raw, *, expected_postcode="12345"):
    return read_capture(raw, expected_postcode=expected_postcode)[0]


def capture_report(options, failures, *, expected_merchants=None):
    """Describe replay coverage, not whether a real run was unattended."""
    accepted = {o["merchant"] for o in options["options"] if o["kind"] == "combined_cart"}
    rejected = {o["merchant"]: o["reason"] for o in options["excluded_combined_carts"]}
    expected = (tuple(merchant for merchant, _ in _VARIANTS.values())
                if expected_merchants is None else tuple(expected_merchants))
    merchants = [
        {"merchant": merchant, "status": "verified" if merchant in accepted
         else failures.get(merchant, rejected.get(merchant, "unverified"))}
        for merchant in expected
    ]
    return {"source": "saved_capture", "complete": bool(expected) and set(expected) <= accepted,
            "merchants": merchants}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("evidence", nargs=2, type=Path, help="the two existing per-article evidence files")
    parser.add_argument("--reviewed", action="store_true", help="rank after reviewing the visible checkout evidence")
    parser.add_argument("--allow-partial", action="store_true",
                        help="include known partial evidence, but exit 2 unless both combined carts qualify")
    parser.add_argument("--expected-postcode", default="12345", help="explicit scope, never taken from checkout data")
    args = parser.parse_args(argv)
    try:
        paths = (args.capture, *args.evidence)
        if not all(p.is_file() and p.stat().st_size <= 1_048_576 for p in paths):
            raise ValueError("Expected regular evidence files under 1 MiB")
        carts, failures = read_capture(json.loads(args.capture.read_text(encoding="utf-8")),
                                       allow_partial=args.allow_partial, expected_postcode=args.expected_postcode)
        if not args.reviewed:
            result = {"status": "needs_review", "carts": [asdict(cart) for cart in carts]}
            if args.allow_partial:
                result["capture_failures"] = failures
        else:
            documents = [json.loads(p.read_text(encoding="utf-8")) for p in args.evidence]
            result = compare_checkout_options(documents, carts)
            result["capture_coverage"] = capture_report(result, failures)
        print(json.dumps(result, ensure_ascii=False))
        incomplete = result.get("capture_coverage", {}).get("complete") is False
        return 2 if incomplete or result["status"] in ("needs_review", "incomplete") else 0
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        parser.exit(1, f"Could not validate checkout capture: {type(exc).__name__}\n")


if __name__ == "__main__":
    raise SystemExit(main())
