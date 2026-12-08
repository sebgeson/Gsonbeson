"""Destination-aware pipeline for reviewed checkout evidence."""

import csv
import json
from dataclasses import asdict
from datetime import date
from decimal import Decimal

from providers.ecb import fetch_rates
from src.export import safe_cell
from src.international import Charge, Quote, compare_quotes


def decode_quote(row):
    data = dict(row)
    for key in ("deliverable", "tax_verified", "import_verified", "in_stock", "compatible"):
        if not isinstance(data[key], bool):
            raise ValueError(f"{key} must be a boolean")
    data["observed_on"] = date.fromisoformat(data["observed_on"])
    for key in ("product", "shipping", "fees", "import_charges"):
        charge = data[key]
        if charge is not None:
            currency = charge["currency"]
            vat_included = charge["vat_included"]
            if not isinstance(currency, str) or not currency:
                raise ValueError("Invalid currency")
            if vat_included is not None and not isinstance(vat_included, bool):
                raise ValueError("Invalid VAT basis")
            amount = Decimal(str(charge["amount"]))
            vat_rate = None if charge.get("vat_rate") is None else Decimal(str(charge["vat_rate"]))
            if not amount.is_finite() or (vat_rate is not None and not vat_rate.is_finite()):
                raise ValueError("Charge values must be finite")
            data[key] = Charge(amount, currency, vat_included, vat_rate)
    return Quote(**data)


def select_evidence(evidence, urls, reached, scope, as_of):
    by_listing = {}
    issues = []
    for line, row in enumerate(evidence, start=1):
        source = row.get("source") if isinstance(row, dict) else None
        issue = {"row": line, "source": source if isinstance(source, str) else None}
        if not isinstance(source, str) or source not in urls:
            issues.append({**issue, "reason": "unexpected_source"})
            continue
        if source not in reached:
            continue
        try:
            quote = decode_quote(row)
            if not all(isinstance(value, str) and value for value in (
                quote.product_id, quote.retailer, quote.dispatch_country,
                quote.destination, quote.delivery_method, quote.condition,
            )):
                raise ValueError("Missing checkout details")
        except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
            issues.append({**issue, "reason": "invalid_quote"})
            continue
        if (quote.product_id, quote.destination, quote.delivery_method) != scope:
            issues.append({**issue, "reason": "different_scope"})
            continue
        if quote.observed_on > as_of:
            issues.append({**issue, "reason": "future_quote"})
            continue
        by_listing.setdefault((source, quote.condition), []).append((line, quote))

    selected = []
    for candidates in by_listing.values():
        latest = max(quote.observed_on for _, quote in candidates)
        current = [(line, quote) for line, quote in candidates if quote.observed_on == latest]
        _, first = current[0]
        if any(quote != first for _, quote in current):
            issues.extend(
                {"row": line, "source": quote.source, "reason": "conflicting_quotes"}
                for line, quote in current
            )
        else:
            selected.append(first)
    return selected, sorted(issues, key=lambda issue: issue["row"])


def run_international(
    fish, urls, product_id, destination, method, evidence, *,
    rates_loader=fetch_rates, as_of=None, export_path=None, db=None, queue=None,
):
    urls = list(dict.fromkeys(urls))
    if not urls:
        raise ValueError("URLs required")
    if not isinstance(evidence, list):
        raise ValueError("Checkout evidence must be a JSON array")

    response = fish.fetch(urls)
    as_of = as_of or date.today()
    blocked = {error.get("url") for error in response.get("errors", [])}
    reached = {
        row.get("url") for row in response.get("results", [])
        if row.get("text") or row.get("html") or row.get("json_ld")
    } - blocked
    quotes, issues = select_evidence(
        evidence, set(urls), reached, (product_id, destination, method), as_of,
    )
    rates = rates_loader() if quotes else {}
    result = compare_quotes(quotes, rates, destination, product_id, method, as_of)
    result["unconfirmed_sources"] = sorted(set(urls) - {quote.source for quote in quotes})
    result["evidence_issues"] = issues
    result["quotes"] = [asdict(quote) for quote in quotes]
    result["rates"] = {key: asdict(rate) for key, rate in rates.items()}
    if db is not None:
        from src.international_store import store_quotes

        store_quotes(db, quotes, rates, as_of, queue)
    if export_path:
        with open(export_path, "x", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["destination", "product_id", "retailer", "source", "quote_json", "rates_json"])
            rates_json = json.dumps(result["rates"], default=str, sort_keys=True)
            for quote in quotes:
                values = (
                    quote.destination, quote.product_id, quote.retailer, quote.source,
                    json.dumps(asdict(quote), default=str, sort_keys=True), rates_json,
                )
                writer.writerow([safe_cell(value) for value in values])
    return result
