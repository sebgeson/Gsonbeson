"""Normalize structured extraction candidates; never assert independent verification."""
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

def amount(value):
    if value is None:
        return None
    if isinstance(value,bool):
        raise ValueError("Invalid amount")
    try:
        n=Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    if not n.is_finite() or n<0:
        raise ValueError("Invalid amount")
    return str(n)

def extract(data, *, source_url, observed):
    url=urlsplit(source_url)
    if url.scheme not in ("https","http") or not url.hostname or url.username or url.password or not observed:
        raise ValueError("Invalid source")
    currency=data.get("currency")
    if currency is not None and (not isinstance(currency,str) or len(currency)!=3 or not currency.isascii() or not currency.isalpha() or currency!=currency.upper()):
        raise ValueError("Invalid currency")
    price,shipping,vat=(amount(data.get(k)) for k in ("price","shipping","vat_amount"))
    if any(v is not None for v in (price,shipping,vat)) and currency is None:
        raise ValueError("Currency required")
    tax=data.get("vat_included")
    if tax is not None and type(tax) is not bool:
        raise ValueError("Invalid VAT flag")
    stock=data.get("stock")
    if stock not in (None,"in_stock","out_of_stock","preorder"):
        raise ValueError("Invalid stock")
    total=None
    if price is not None and shipping is not None and tax is True and data.get("shipping_vat_included") is True:
        total=str(Decimal(price)+Decimal(shipping))
    return {"product_id":data.get("product_id"),"variant":data.get("variant"),"price":price,"shipping":shipping,"vat_amount":vat,"vat_included":tax,"currency":currency,"stock":stock,"total":total,"source_url":source_url,"observed":observed,"verified":False}
