"""Create a local basket for the manual checkout guide; does not open stores."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlencode

from providers.fallback import search_queries

SERVICE = "PostNord bemannat ombud"
HOME_SERVICE = "PostNord hemleverans"
SHOPS = {"mekanika.se": "https://www.mekanika.se/kassa",
         "oljemagasinet.se": "https://www.oljemagasinet.se/kassa"}
DELIVERY_SHOPS = {
    SERVICE: SHOPS,
    HOME_SERVICE: {"ak24.se": "https://www.ak24.se/"},
}
DELIVERY_FLAGS = {"pickup": SERVICE, "home": HOME_SERVICE}


def shops_for(basket):
    return DELIVERY_SHOPS[basket.get("delivery", SERVICE)]


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/-]{0,62}[A-Za-z0-9]|[A-Za-z0-9]")
_BRAND = re.compile(r"[\w][\w .&+/-]{0,63}", re.UNICODE)


def local_json(path):
    if not Path(path).is_file():
        raise ValueError("En lokal JSON-fil krävs.")
    with Path(path).open("rb") as f:
        data = f.read(1_048_577)
    if len(data) > 1_048_576:
        raise ValueError("JSON-filen är för stor.")
    return json.loads(data)


def normalize_items(items):
    if not isinstance(items, dict) or not 1 <= len(items) <= 50:
        raise ValueError("Listan måste ha 1–50 artiklar.")
    normalized = {}
    for sku, spec in items.items():
        if not isinstance(sku, str) or not _ID.fullmatch(sku) or sku.casefold() in normalized:
            raise ValueError("Felaktigt eller dubblerat artikelnummer.")
        if not isinstance(spec, dict) or set(spec) != {"brand", "quantity"}:
            raise ValueError("Märke och fysiskt antal krävs för varje artikel.")
        brand, qty = spec["brand"], spec["quantity"]
        if (not isinstance(brand, str) or not _BRAND.fullmatch(brand)
            or brand != brand.strip() or type(qty) is not int or not 1 <= qty <= 9999):
            raise ValueError("Ogiltigt märke eller antal.")
        normalized[sku.casefold()] = {"brand": brand, "quantity": qty}
    return normalized


def normalize_basket(data):
    if (not isinstance(data, dict) or not {"postcode", "items"} <= set(data) <= {"postcode", "items", "delivery"}
        or not isinstance(data["postcode"], str) or not re.fullmatch(r"[0-9]{5}", data["postcode"])):
        raise ValueError("Ange exakt ett svenskt postnummer med fem siffror.")
    result = {"postcode": data["postcode"], "items": normalize_items(data["items"])}
    if "delivery" in data:
        delivery = data["delivery"]
        if not isinstance(delivery, str) or delivery not in DELIVERY_SHOPS:
            raise ValueError("Välj PostNord bemannat ombud eller PostNord hemleverans.")
        result["delivery"] = delivery
    return result


def same_items(a, b):
    return {sku:(spec["brand"].casefold(), spec["quantity"]) for sku,spec in a.items()} == {
        sku:(spec["brand"].casefold(), spec["quantity"]) for sku,spec in b.items()}


def basket_cases(data):
    """Reuse the planner without representing any separate orders or prices."""
    return [{"case": {"brand": item["brand"], "product_id": sku, "quantity": item["quantity"],
                       "postcode": data["postcode"], "currency": "SEK", "delivery_method": data.get("delivery", SERVICE),
                       "approved_hosts": list(shops_for(data))}, "observations": []}
            for sku, item in data["items"].items()]


def search_links(basket):
    """External navigation is optional and user-driven; never transmit postcode or quantity."""
    basket = normalize_basket(basket)
    return [
        {"merchant": merchant, "article": sku, "brand": row["brand"],
         "url": "https://www.google.com/search?" +
                urlencode({"q": search_queries(row["brand"], sku, merchant)[0]})}
        for merchant in shops_for(basket)
        for sku, row in basket["items"].items()
    ]


def collect_basket(ask=input, *, delivery=SERVICE, say=print):
    """Retry invalid fields without losing the list in progress."""
    def prompt(label, is_valid, error, *, clean=str.strip):
        while True:
            value = clean(ask(label))
            if is_valid(value):
                return value
            say(error)

    postal = prompt("Svenskt postnummer för leverans: ",
                    lambda value: re.fullmatch(r"[0-9]{5}", value),
                    "Ange ett svenskt postnummer med fem siffror.",
                    clean=lambda value: value.replace(" ", ""))
    n = prompt("Antal olika artiklar (1–50): ",
               lambda value: re.fullmatch(r"[1-9][0-9]?", value) and int(value) <= 50,
               "Ange mellan 1 och 50 artiklar.")
    rows = {}
    for i in range(1, int(n) + 1):
        while True:
            sku = prompt(f"Exakt artikelnummer {i}: ", _ID.fullmatch, "Ogiltigt artikelnummer.").casefold()
            if sku not in rows:
                break
            say("Dubblerat artikelnummer.")
        brand = prompt("Märke: ", _BRAND.fullmatch, "Ogiltigt märke.")
        qty = prompt("Fysiskt antal (inte antal förpackningar): ",
                     lambda value: re.fullmatch(r"[1-9][0-9]{0,3}", value),
                     "Ogiltigt fysiskt antal.")
        rows[sku] = {"brand": brand, "quantity": int(qty)}
    data = {"postcode": postal, "items": rows}
    if delivery != SERVICE:
        data["delivery"] = delivery
    return normalize_basket(data)


def save_new(path, data):
    if Path(path).suffix.lower() != ".json":
        raise ValueError("Välj ett nytt filnamn som slutar på .json.")
    with Path(path).open("x", encoding="utf-8") as file:
        file.write(json.dumps(data, ensure_ascii=True, indent=2) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--delivery", choices=DELIVERY_FLAGS, default="pickup", help="pickup (standard) eller home (AK24)")
    args = parser.parse_args(argv)
    try:
        save_new(args.output, collect_basket(delivery=DELIVERY_FLAGS[args.delivery]))
        print("Inköpslista sparad. Ingen butik kontaktades.")
    except FileExistsError:
        parser.exit(1, "Filen finns redan och skrevs inte över.\n")
    except (ValueError, EOFError, KeyboardInterrupt, OSError) as exc:
        parser.exit(1, (str(exc) if isinstance(exc, ValueError) else "Ingen inköpslista sparades.") + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
