"""Destination-specific verified checkout quotes; no inferred tax or customs rates."""
from dataclasses import dataclass
from decimal import Decimal
from datetime import date
from src.currency import gross_sek
from src.engine import Offer, rank

EU=frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())

@dataclass(frozen=True)
class Charge:
    amount: Decimal
    currency: str
    vat_included: bool
    vat_rate: Decimal | None = None

@dataclass(frozen=True)
class Quote:
    product_id: str
    retailer: str
    dispatch_country: str
    destination: str
    delivery_method: str
    product: Charge
    shipping: Charge
    fees: Charge
    import_charges: Charge
    source: str
    observed_on: date
    deliverable: bool
    tax_verified: bool
    import_verified: bool
    in_stock: bool
    compatible: bool
    condition: str = "new"

def compare_quotes(quotes, rates, destination, product_id, method, as_of, max_age_days=7, condition="new"):
    if destination not in EU | {"NO"} or max_age_days < 0:
        raise ValueError("Unsupported destination or freshness policy")
    offers, excluded = [], []
    for q in quotes:
        try:
            if (q.destination,q.product_id,q.delivery_method,q.condition)!=(destination,product_id,method,condition):
                raise ValueError("Different comparison scope")
            if not q.source or not 0 <= (as_of-q.observed_on).days <= max_age_days:
                raise ValueError("Missing or stale quote")
            if not all(v is True for v in (q.deliverable,q.tax_verified,q.import_verified,q.in_stock,q.compatible)):
                raise ValueError("Unverified delivery, tax, import, stock or compatibility")
            def convert(c):
                if c is None:
                    raise ValueError("Unknown charge")
                if c.vat_included is False and (c.vat_rate is None or not c.vat_rate.is_finite() or not 0 <= c.vat_rate <= 1):
                    raise ValueError("Invalid VAT rate")
                r=rates[c.currency]
                if r.currency!=c.currency or not 0 <= (as_of-r.observed_on).days <= max_age_days:
                    raise ValueError("Invalid or stale rate")
                if c.currency=="SEK" and r.sek_per_unit!=1:
                    raise ValueError("Invalid SEK rate")
                return gross_sek(c.amount,r,c.vat_included,c.vat_rate)
            p,s,f,i=map(convert,(q.product,q.shipping,q.fees,q.import_charges))
            if p<=0:
                raise ValueError("Invalid product price")
            offers.append(Offer(q.product_id,q.retailer,p,s,f+i,True,True,True,q.condition))
        except (ValueError,KeyError,ArithmeticError,TypeError) as exc:
            excluded.append((q.retailer,str(exc)))
    return {"ranking":rank(offers,product_id,condition),"excluded":excluded}
