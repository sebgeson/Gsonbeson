from dataclasses import replace
from src.currency import gross_sek

def normalize_currency(offer, rate, as_of, vat_included, vat_rate=None, max_age_days=7):
    age = (as_of - rate.observed_on).days
    if age < 0 or age > max_age_days or rate.currency != offer.currency:
        raise ValueError("Invalid or stale currency rate")
    if offer.currency == "SEK" and rate.sek_per_unit != 1:
        raise ValueError("SEK rate must be one")
    def convert(amount):
        return None if amount is None else gross_sek(amount, rate, vat_included, vat_rate)
    # All components must share the declared VAT basis and rate.
    return replace(offer, price=convert(offer.price), shipping=convert(offer.shipping),
                   fees=convert(offer.fees), currency="SEK")
