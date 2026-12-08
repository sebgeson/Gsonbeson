from decimal import Decimal
from dataclasses import dataclass
from datetime import date

@dataclass(frozen=True)
class Rate:
    currency: str
    sek_per_unit: Decimal
    observed_on: date
    source: str

def gross_sek(amount, rate, vat_included, vat_rate=None):
    if not rate.source or not rate.sek_per_unit.is_finite() or rate.sek_per_unit <= 0:
        raise ValueError("Invalid exchange rate")
    if not amount.is_finite() or amount < 0:
        raise ValueError("Invalid amount")
    if vat_included is False:
        if vat_rate is None or not vat_rate.is_finite() or vat_rate < 0:
            raise ValueError("VAT rate required")
        amount *= 1 + vat_rate
    elif vat_included is not True:
        raise ValueError("Unknown VAT basis")
    return amount * rate.sek_per_unit
