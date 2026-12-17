"""Record a personally reviewed guest checkout, locally and without personal data."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import re

from examples.manual_basket import (
    HOME_SERVICE, SERVICE, local_json, normalize_basket, normalize_items, same_items, save_new, shops_for,
)
from src.checkout_validation import CHECKOUT_MAX_AGE
from src.combined_checkout import ReviewedCart

_AMOUNT = re.compile(r"[0-9]{1,6}(?:[.,][0-9]{1,2})?")
_FIELDS = {"merchant", "observed", "postcode", "delivery", "currency", "items",
           "vat_included", "goods", "shipping", "fees", "total"}
_SHOP_NAMES = {"mekanika.se": "Mekanika", "oljemagasinet.se": "Oljemagasinet", "ak24.se": "AK24"}
_SCOPE = {"7506": 2, "5007": 2}
_LEGACY_BASKET = {"postcode": "12345", "items": {
    sku: {"brand": "OSRAM", "quantity": quantity} for sku, quantity in _SCOPE.items()}}


def _amount(raw):
    if not isinstance(raw, str) or not _AMOUNT.fullmatch(raw.strip()):
        raise ValueError("Ange belopp i kronor, till exempel 39 eller 39,00.")
    return Decimal(raw.strip().replace(",", "."))


def read_manual(data, *, basket=None, legacy_postcode=None, require_available=False, allow_unavailable=False):
    """Only explicit reviewed fields; this attestation is not live collection."""
    if not isinstance(data, dict) or set(data) - {"checkout_available"} != _FIELDS:
        raise ValueError("Underlaget har okända eller saknade fält.")
    available = data.get("checkout_available")
    if (require_available or "checkout_available" in data) and not (
            available is True or (allow_unavailable and available is False)):
        raise ValueError("Bekräfta att varorna går att köpa och att kassan inte är spärrad.")
    shop = data["merchant"]
    if basket is None:
        items = data["items"]
        if (not isinstance(items, dict) or set(items) != set(_SCOPE) or
            any(type(v) is not int for v in items.values()) or items != _SCOPE):
            raise ValueError("Ange två fysiska lampor av varje artikel.")
        expected = _LEGACY_BASKET if legacy_postcode is None else dict(_LEGACY_BASKET, postcode=legacy_postcode)
    else:
        expected = normalize_basket(basket)
        if not same_items(normalize_items(data["items"]), expected["items"]):
            raise ValueError("Artikelnummer, märke eller antal stämmer inte med inköpslistan.")
    delivery = expected.get("delivery", SERVICE)
    shops = shops_for(expected)
    if not isinstance(shop, str) or shop not in shops:
        raise ValueError("Butiken stöds inte för listans leveranssätt.")
    if (data["postcode"] != expected["postcode"] or data["delivery"] != delivery or
        data["currency"] != "SEK" or data["vat_included"] is not True):
        raise ValueError(f"Kassan måste visa listans postnummer, {delivery} och SEK inklusive moms.")
    stamp = _observation_time(data["observed"])
    amounts = [_amount(data[k]) for k in ("goods", "shipping", "fees", "total")]
    if sum(amounts[:3]) != amounts[3]:
        raise ValueError("Varor + frakt + avgifter stämmer inte med visad totalsumma.")
    spec = ",".join(f"{sku}={item['quantity']}" for sku,item in expected["items"].items())
    return ReviewedCart(shops[shop], stamp.isoformat(), expected["postcode"], delivery, "SEK", spec,
                        *(format(n, ".2f") for n in amounts), evidence_origin="manual_checkout_review")


def _observation_time(observed):
    if not isinstance(observed, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?(?:Z|[+-][0-9]{2}:[0-9]{2})",
            observed):
        raise ValueError("Ange den faktiska observationstiden med UTC-offset, till exempel 2026-12-14T03:30+01:00.")
    return datetime.fromisoformat(observed.replace("Z", "+00:00")).astimezone(timezone.utc)


def _require_fresh(stamp, now):
    checked = datetime.now(timezone.utc) if now is None else now
    if not timedelta(0) <= checked - stamp <= CHECKOUT_MAX_AGE:
        raise ValueError("Observationstiden får inte vara gammal eller ligga i framtiden.")


def _choose_shop(ask, basket):
    choices = {str(i): shop for i, shop in enumerate(shops_for(basket), 1)}
    menu = ", ".join(f"{key} {_SHOP_NAMES[shop]}" for key, shop in choices.items())
    choice = ask(f"Butik ({menu}): ").strip()
    if choice not in choices:
        raise ValueError("Välj en butik som visas för listans leveranssätt.")
    return choices[choice]


def read_blocked(data, *, basket):
    """Validate a scoped block notice, including older notices stored with amounts."""
    if not isinstance(data, dict) or data.get("checkout_available") is not False:
        raise ValueError("En uttrycklig spärrmarkering krävs.")
    if "basket" not in data:
        cart = read_manual(data, basket=basket, require_available=True, allow_unavailable=True)
        return data["merchant"], _observation_time(cart.observed)
    if set(data) != {"merchant", "observed", "basket", "checkout_available"}:
        raise ValueError("Spärrmarkeringen har okända eller saknade fält.")
    expected = normalize_basket(basket)
    merchant = data["merchant"]
    if (not isinstance(merchant, str) or merchant not in shops_for(expected)
            or normalize_basket(data["basket"]) != expected):
        raise ValueError("Spärren måste gälla den aktuella listan och leveransen.")
    return merchant, _observation_time(data["observed"])


def collect_blocked(ask=input, *, basket, now=None):
    """Record an explicit, observed block even when no checkout totals exist."""
    expected = normalize_basket(basket)
    merchant = _choose_shop(ask, expected)
    stamp = _observation_time(ask(
        "När såg du spärren? YYYY-MM-DDTHH:MM+01:00 eller annan faktisk UTC-offset: ").strip())
    _require_fresh(stamp, now)
    delivery = expected.get("delivery", SERVICE)
    if ask(f"Stoppade kassan köpet för den här listan, postnummer {expected['postcode']} "
           f"och {delivery}? (ja/nej): ").strip().lower() != "ja":
        raise ValueError("Ingen spärr sparades utan din bekräftelse.")
    return {"merchant": merchant, "observed": stamp.isoformat(),
            "basket": expected, "checkout_available": False}


def collect(ask=input, *, now=None, basket=None, legacy_postcode=None, allow_unavailable=False):
    """Prompt for actual visible fields. No timestamps, prices or attestations are assumed."""
    expected = (dict(_LEGACY_BASKET, postcode=legacy_postcode or _LEGACY_BASKET["postcode"])
                if basket is None else normalize_basket(basket))
    delivery = expected.get("delivery", SERVICE)
    merchant = _choose_shop(ask, expected)
    observed = ask("När såg du beloppen? YYYY-MM-DDTHH:MM+01:00 eller annan faktisk UTC-offset: ").strip()
    postal = ask("Postnummer som kassan visar: ").replace(" ", "")
    parts = {}
    for sku, item in expected["items"].items():
        brand = item["brand"]
        raw = ask(f"Fysiskt antal i kassan för {brand} {sku}, inte paket: ").strip()
        if not re.fullmatch(r"[1-9][0-9]{0,3}", raw):
            raise ValueError("Ange ett heltal mellan 1 och 9999 för varje artikel.")
        qty = int(raw)
        parts[sku] = qty if basket is None else {"brand": brand, "quantity": qty}
    if basket is not None and ask("Matchar kassans artikelnummer och märken listan, utan extra rader? (ja/nej): ").strip().lower() != "ja":
        raise ValueError("Kassan måste motsvara exakt inköpslistan.")
    selected = ("PostNord: Leverans hem eller till företaget (inte ombud, paketbox eller FedEx)"
                if delivery == HOME_SERVICE else "bemannat PostNord-ombud")
    if ask(f"Visas valt {selected} och alla belopp i SEK inklusive moms? (ja/nej): ").strip().lower() != "ja":
        raise ValueError("Leveranssätt, valuta och moms behöver bekräftas.")
    data = {"merchant": merchant, "observed": observed, "postcode": postal,
            "delivery": delivery, "currency": "SEK", "items": parts, "vat_included": True}
    for key, question in (
        ("goods", "Varusumma från kassan"),
        ("shipping", "Frakt från kassan"),
        ("fees", "Övriga avgifter (0 endast om inga visas)"),
        ("total", "Totalsumma som faktiskt visas"),
    ):
        data[key] = ask(question + ": ").strip()
    cart = read_manual(data, basket=basket, legacy_postcode=legacy_postcode)
    _require_fresh(_observation_time(cart.observed), now)
    if ask("Är alla belopp hämtade från den här kassan, inte en katalog eller förkalkyl? (ja/nej): ").strip().lower() != "ja":
        raise ValueError("Inget underlag sparades utan din granskning.")
    availability = ask("Går varorna att köpa i de angivna antalen och kan du gå vidare i kassan, utan lager- eller orderhinder? (ja/nej): ").strip().lower()
    if availability != "ja" and not (allow_unavailable and availability == "nej"):
        raise ValueError("Kassan gick inte att bekräfta som köpbar. Inget underlag sparades.")
    data["checkout_available"] = availability == "ja"
    # Reuse normalized data, not prompt text or links.
    for key in ("goods", "shipping", "fees", "total", "observed"):
        data[key] = getattr(cart, key)
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new .json file; never overwritten")
    parser.add_argument("--basket", type=Path, help="use a custom local basket instead of the four demo lamps")
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != ".json":
        parser.error("Choose a new .json file.")
    try:
        print("Ange endast vad som syns i kassan. Skriv inte in namn, adress eller kontouppgifter här.")
        data = collect() if args.basket is None else collect(basket=normalize_basket(local_json(args.basket)))
        save_new(args.output, data)
        print("Sparat som manuellt granskat kassaunderlag. Ingen butik kontaktades.")
    except FileExistsError:
        parser.exit(1, "Filen finns redan och skrevs inte över. Välj ett nytt filnamn.\n")
    except (ValueError, EOFError, KeyboardInterrupt, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Kunde inte slutföra granskningen."
        parser.exit(1, reason + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
