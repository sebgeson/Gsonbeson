"""Offline-only acceptance suite for a future, explicitly approved quote adapter."""
import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import re

from examples.manual_basket import HOME_SERVICE, SERVICE, normalize_basket, normalize_items, same_items
from src.checkout_validation import CHECKOUT_MAX_AGE

_MONEY = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,2})?")
_AMOUNTS = ("goods", "shipping", "fees", "discount", "total")
_FIELDS = frozenset(("issuer", "source", "state", "guest_mode", "country", "postcode",
                     "delivery", "currency", "vat_included", "observed", "items", *_AMOUNTS))
_LINE_FIELDS = frozenset(("brand", "quantity", "packs", "units_per_pack", "in_stock"))
_STOP_STATES = frozenset(("access_blocked", "account_required", "rate_limited", "no_quote"))


def _stop(reason):
    return {"accepted_in_test": False, "reason": reason, "rankable": False}


def _scope(quote, basket):
    return (quote["country"], quote["postcode"], quote["delivery"], quote["currency"]) == (
        "SE", basket["postcode"], basket.get("delivery", SERVICE), "SEK")


def _fresh(quote, now):
    value = quote["observed"]
    if not isinstance(value, str) or "T" not in value:
        return False
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.utcoffset() is not None and timedelta(0) <= now - dt <= CHECKOUT_MAX_AGE
    except (ValueError, TypeError, OverflowError):
        return False


def _items(quote, basket):
    rows = quote["items"]
    if not isinstance(rows, dict) or not 1 <= len(rows) <= 50:
        return "basket_mismatch"
    flat = {}
    packages = {}
    for article, spec in rows.items():
        if not isinstance(article, str) or not isinstance(spec, dict) or set(spec) != _LINE_FIELDS:
            return "basket_mismatch"
        if spec["in_stock"] is not True:
            return "availability_unconfirmed"
        packs, units, quantity = (spec[k] for k in ("packs", "units_per_pack", "quantity"))
        if any(type(n) is not int or not 1 <= n <= 9999 for n in (packs, units, quantity)) or packs * units != quantity:
            return "package_count_mismatch"
        flat[article] = {"brand": spec["brand"], "quantity": quantity}
        packages[article.casefold()] = (packs, units)
    try:
        if not same_items(normalize_items(flat), basket["items"]):
            return "basket_mismatch"
    except (TypeError, ValueError):
        return "basket_mismatch"
    return packages


def _money(quote):
    if any(not isinstance(quote[k], str) or not _MONEY.fullmatch(quote[k]) for k in _AMOUNTS):
        return None
    costs = tuple(Decimal(quote[k]) for k in _AMOUNTS)
    goods, freight, fees, discount, total = costs
    if discount > goods + freight + fees or goods + freight + fees - discount != total:
        return None
    return costs


def evaluate(basket, candidate, reference, *, allowed_method_pairs=(), now=None):
    """Test a normalized quote against a separately obtained and trusted baseline.

    allowed_method_pairs is operator-owned policy; neither report is authority.
    Labels in mock evidence do not prove merchant permission or guest isolation
    in reality. This function has no path to a production ranking or purchase.
    """
    now = datetime.now(timezone.utc) if now is None else now
    basket = normalize_basket(basket)
    if not isinstance(candidate, dict) or set(candidate) not in (
        _FIELDS, {"issuer", "source", "state"}
    ):
        return _stop("invalid_quote_fields")
    issuer = candidate["issuer"]
    if (not isinstance(issuer, str)
        or (issuer, basket.get("delivery", SERVICE)) not in allowed_method_pairs):
        return _stop("issuer_not_approved")
    if candidate["source"] != "partner_quote":
        return _stop("not_partner_quote")
    state = candidate["state"]
    if state != "final_pre_order_quote":
        return _stop(state if isinstance(state, str) and state in _STOP_STATES else "quote_not_final")
    if set(candidate) != _FIELDS:
        return _stop("invalid_quote_fields")
    if candidate["guest_mode"] != "isolated_guest":
        return _stop("guest_scope_unconfirmed")
    if not _scope(candidate, basket):
        return _stop("delivery_scope_mismatch")
    if candidate["vat_included"] is not True:
        return _stop("vat_unconfirmed")
    if not _fresh(candidate, now):
        return _stop("invalid_or_stale_quote_time")
    candidate_items = _items(candidate, basket)
    if isinstance(candidate_items, str):
        return _stop(candidate_items)
    costs = _money(candidate)
    if costs is None:
        return _stop("incomplete_or_inconsistent_costs")

    if (not isinstance(reference, dict) or set(reference) != _FIELDS
        or reference["issuer"] != issuer or reference["source"] != "manual_checkout_review"
        or reference["state"] != "final_pre_order_quote" or reference["guest_mode"] != "isolated_guest"
        or not _scope(reference, basket) or reference["vat_included"] is not True
        or not _fresh(reference, now)):
        return _stop("independent_reference_missing")
    left = datetime.fromisoformat(candidate["observed"].replace("Z", "+00:00"))
    right = datetime.fromisoformat(reference["observed"].replace("Z", "+00:00"))
    if abs(left - right) > timedelta(minutes=15):
        return _stop("reference_not_contemporaneous")
    ref_items = _items(reference, basket)
    if isinstance(ref_items, str) or ref_items != candidate_items:
        return _stop("reference_items_differ")
    if _money(reference) != costs:
        return _stop("reference_amounts_differ")
    return {"accepted_in_test": True, "reason": "matches_independent_reference", "rankable": False}


def fixtures():
    basket = {"postcode": "12345", "items": {"QA-1": {"brand": "Exempel", "quantity": 2},
                                           "QA-2": {"brand": "Demo", "quantity": 1}}}
    candidate = {
        "issuer": "demobutik.invalid", "source": "partner_quote", "state": "final_pre_order_quote",
        "guest_mode": "isolated_guest", "country": "SE", "postcode": "12345", "delivery": SERVICE,
        "currency": "SEK", "vat_included": True, "observed": "2026-12-14T09:50:00Z",
        "items": {"QA-1": {"brand": "Exempel", "quantity": 2, "packs": 1, "units_per_pack": 2, "in_stock": True},
                  "QA-2": {"brand": "Demo", "quantity": 1, "packs": 1, "units_per_pack": 1, "in_stock": True}},
        "goods": "230.00", "shipping": "45.00", "fees": "5.00", "discount": "10.00", "total": "270.00",
    }
    reference = {
        "issuer": "demobutik.invalid", "source": "manual_checkout_review", "state": "final_pre_order_quote",
        "guest_mode": "isolated_guest", "country": "SE", "postcode": "12345", "delivery": SERVICE,
        "currency": "SEK", "vat_included": True, "observed": "2026-12-14T09:55:00Z",
        "items": {"qa-1": {"brand": "EXEMPEL", "quantity": 2, "packs": 1, "units_per_pack": 2, "in_stock": True},
                  "qa-2": {"brand": "DEMO", "quantity": 1, "packs": 1, "units_per_pack": 1, "in_stock": True}},
        "goods": "230", "shipping": "45", "fees": "5", "discount": "10", "total": "270",
    }
    return basket, candidate, reference


def run_suite():
    basket, candidate, reference = fixtures()
    now = datetime(2026, 12, 14, 10, tzinfo=timezone.utc)
    allow = {("demobutik.invalid", SERVICE)}
    cases = []

    def record(label, expected, *, cand=candidate, ref=reference, allowed=allow):
        result = evaluate(basket, cand, ref, allowed_method_pairs=allowed, now=now)
        cases.append({"check": label, "expected": expected, "observed": result["reason"],
                      "pass": result["reason"] == expected and not result["rankable"]
                              and result["accepted_in_test"] == (expected == "matches_independent_reference")})

    record("reviewed_whole_cart", "matches_independent_reference")
    record("approval_absent", "issuer_not_approved", allowed=set())
    record("approval_for_wrong_delivery", "issuer_not_approved", allowed={("demobutik.invalid", HOME_SERVICE)})
    record("estimated_checkout", "quote_not_final", cand=dict(candidate, state="estimate"))
    for state in sorted(_STOP_STATES):
        record(state, state, cand={"issuer": candidate["issuer"], "source": "partner_quote", "state": state})
    record("catalog_price", "not_partner_quote", cand=dict(candidate, source="product_feed"))
    record("guest_not_isolated", "guest_scope_unconfirmed", cand=dict(candidate, guest_mode="existing_session"))
    for key, value in (("delivery", HOME_SERVICE), ("postcode", "99999"), ("currency", "EUR"), ("country", "NO")):
        record("wrong_"+key, "delivery_scope_mismatch", cand=dict(candidate, **{key:value}))
    record("vat_missing", "vat_unconfirmed", cand=dict(candidate, vat_included=False))
    for label, stamp in (("stale","2026-12-13T09:59:59Z"), ("future","2026-12-14T10:00:01Z"),
                         ("missing_timezone","2026-12-14T09:50:00")):
        record(label, "invalid_or_stale_quote_time", cand=dict(candidate, observed=stamp))
    for field,value,reason in (("quantity",1,"package_count_mismatch"),
                              ("brand","Annan","basket_mismatch"),
                              ("packs",2,"package_count_mismatch"),
                              ("in_stock",False,"availability_unconfirmed")):
        changed = deepcopy(candidate)
        changed["items"]["QA-1"][field] = value
        record("wrong_"+field, reason, cand=changed)
    changed = deepcopy(candidate)
    del changed["items"]["QA-2"]
    record("missing_article", "basket_mismatch", cand=changed)
    record("unknown_shipping", "incomplete_or_inconsistent_costs", cand=dict(candidate, shipping=None))
    record("total_does_not_add_up", "incomplete_or_inconsistent_costs", cand=dict(candidate, total="271"))
    record("unexpected_sensitive_field", "invalid_quote_fields", cand=dict(candidate, email="not-used"))
    record("no_manual_reference", "independent_reference_missing", ref=None)
    record("quote_cannot_verify_itself", "independent_reference_missing", ref=candidate)
    record("reference_time_mismatch", "reference_not_contemporaneous", ref=dict(reference, observed="2026-12-14T09:30:00Z"))
    record("same_total_wrong_freight", "reference_amounts_differ", ref=dict(reference, goods="225", shipping="50"))
    return {"mode": "offline_fixture_only", "rankable": False, "merchant_api_tested": False,
            "network_requests": 0, "passed": sum(case["pass"] for case in cases), "checks": cases}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable results, no raw quotes")
    args = parser.parse_args(argv)
    report = run_suite()
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        for case in report["checks"]:
            status = "OK" if case["pass"] else "FAIL"
            print(f"{status:4} {case['check']}: {case['observed']}")
        print(f"Godkända offlinekontroller: {report['passed']}/{len(report['checks'])}. Inga externa anrop.")
    return 0 if report["passed"] == len(report["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
