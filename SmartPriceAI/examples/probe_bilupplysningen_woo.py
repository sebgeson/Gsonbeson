"""One fixed public WooCommerce basket probe; does not place or pay orders."""
import argparse
import re
from datetime import datetime, timezone
from decimal import Decimal
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

HOST = "bilupplysningen.se"
BASE = "https://" + HOST + "/wp-json/wc/store/v1"
PRODUCT = "/products?" + urlencode({"slug": "ba15s-p21w-osram-original-line"})


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _sek(totals, field):
    if totals.get("currency_code") != "SEK" or totals.get("currency_minor_unit") != 2:
        raise ValueError("unexpected currency")
    amount = totals.get(field)
    if not isinstance(amount, str) or not amount.isascii() or not amount.isdigit() or len(amount) > 12:
        raise ValueError("missing amount")
    return str(Decimal(amount).scaleb(-2))


def extract(cart, product_id, *, postcode="12345"):
    items = cart.get("items") or []
    if [(i.get("id"), i.get("quantity")) for i in items] != [(product_id, 2)]:
        raise ValueError("unexpected basket")
    actual = cart.get("shipping_address") or {}
    if actual.get("country") != "SE" or str(actual.get("postcode", "")).replace(" ", "") != postcode:
        raise ValueError("destination not confirmed")
    packages = cart.get("shipping_rates") or []
    rates = []
    for package in packages:
        for rate in package.get("shipping_rates", []):
            price = Decimal(_sek(rate, "price")) + Decimal(_sek(rate, "taxes"))
            rates.append({"label": rate["name"], "shipping_incl_vat": str(price),
                          "selected": rate.get("selected") is True})
    totals = cart["totals"]
    return {
        "rate_options": rates,
        "cart_items": _sek(totals, "total_items"),
        "cart_shipping": _sek(totals, "total_shipping"),
        "cart_fees": _sek(totals, "total_fees"),
        "cart_total": _sek(totals, "total_price"),
        "cart_total_tax": _sek(totals, "total_tax"),
        "shipping_calculated": cart.get("has_calculated_shipping") is True,
        "classification": "cart_candidate_unreviewed" if rates else "cart_has_no_rates",
    }


def probe(postcode, city):
    if not re.fullmatch(r"[0-9]{5}", postcode) or not re.fullmatch(r"[\w -]{1,60}", city):
        raise ValueError("Ange postnummer och ort utan kontaktuppgifter.")
    destination = dict(country="SE", postcode=postcode, city=city)
    opener = build_opener(NoRedirect())
    token = None
    step = "initial"
    current = None
    out = {"source": HOST, "observed": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "scope": dict(destination, quantity=2, sku="OS7506")}

    def call(path, body=None):
        nonlocal token, step
        step = path.split("?", 1)[0]
        if path not in (PRODUCT, "/cart", "/cart/add-item", "/cart/update-customer", "/cart/remove-item"):
            raise ValueError("unexpected route")
        headers = {"Accept": "application/json"}
        if token:
            headers["Cart-Token"] = token
        if body is not None:
            if not token:
                raise ValueError("missing anonymous cart token")
            headers["Content-Type"] = "application/json"
        data = None if body is None else json.dumps(body).encode()
        with opener.open(Request(BASE+path, data=data, headers=headers), timeout=12) as res:
            if urlsplit(res.geturl()).hostname != HOST:
                raise ValueError("unexpected host")
            if res.headers.get_content_type() != "application/json":
                raise ValueError("expected public Store API JSON")
            raw = res.read(1_000_001)
            if len(raw) > 1_000_000:
                raise ValueError("response exceeded limit")
            token = res.headers.get("Cart-Token") or token
            return json.loads(raw)

    try:
        products = call(PRODUCT)
        if len(products) != 1:
            raise ValueError("ambiguous product")
        product = products[0]
        if (product["sku"] != "OS7506" or product["is_in_stock"] is not True
                or product.get("add_to_cart", {}).get("minimum") != 1
                or urlsplit(product["permalink"]).hostname != HOST):
            raise ValueError("product, minimum quantity or stock unconfirmed")
        product_id = product["id"]
        out.update(product_url=product["permalink"], unit_price=_sek(product["prices"], "price"))
        current = call("/cart")
        if not token or current.get("items") != []:
            current = None
            raise ValueError("could not establish a fresh empty guest cart")
        current = call("/cart/add-item", {"id": product_id, "quantity": 2})
        if [(i.get("id"), i.get("quantity")) for i in current.get("items", [])] != [(product_id, 2)]:
            raise ValueError("unexpected basket")
        current = call("/cart/update-customer", {"shipping_address": destination, "billing_address": destination})
        out.update(extract(current, product_id, postcode=postcode))
    except HTTPError as exc:
        out.update(classification="http_error", step=step, http_status=exc.code)
    except (TimeoutError, URLError):
        out.update(classification="network_failure", step=step)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        out.update(classification="unconfirmed", step=step, detail=str(exc) if type(exc) is ValueError else type(exc).__name__)
    finally:
        if current and current.get("items"):
            try:
                for item in current["items"]:
                    call("/cart/remove-item", {"key": item["key"]})
                out["test_cart_cleared"] = True
            except (OSError, ValueError, KeyError):
                out["test_cart_cleared"] = False
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--postcode", required=True, help="fem siffror, ange testets destination uttryckligen")
    parser.add_argument("--city", required=True)
    parser.add_argument("--confirm-authorized-test", required=True, action="store_true",
                        help="intyga att butiken har godkänt ett externt test av en gästvarukorg")
    opts = parser.parse_args()
    print(json.dumps(probe(opts.postcode, opts.city), ensure_ascii=False, indent=2))
