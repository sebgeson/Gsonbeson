"""Conservative retailer-specific extraction from TinyFish markdown."""
import re
from decimal import Decimal
from datetime import datetime, timezone
from urllib.parse import urlsplit
from src.validation import normalize_id

HOSTS={"rearon.se":"Rearon","www.rearon.se":"Rearon",
       "www.mekonomen.se":"Mekonomen","mekonomen.se":"Mekonomen",
       "www.autodoc.se":"Autodoc","autodoc.se":"Autodoc"}
MONEY=r"(\d+(?:[,.]\s*\d{2})?)\s*kr"
def money(value):
    return str(Decimal(value.replace(" ","").replace(",",".")))
def unique(pattern,text):
    values={money(v) for v in re.findall(pattern,text,re.I)}
    return next(iter(values)) if len(values)==1 else None

def extract(results, product_id, *, observed_at=None):
    stamp=observed_at or datetime.now(timezone.utc)
    if stamp.utcoffset() is None:
        raise ValueError("Timezone required")
    rows=[]
    for result in results:
        url=result.get("final_url") or result.get("url") or ""
        parsed=urlsplit(url)
        retailer=HOSTS.get(parsed.hostname)
        original=urlsplit(result.get("url") or "")
        if parsed.scheme!="https" or not retailer or HOSTS.get(original.hostname)!=retailer or original.scheme!="https":
            continue
        if parsed.username or parsed.password or parsed.port not in (None,443):
            continue
        text=result.get("text") or ""
        if retailer=="Rearon":
            ids=re.findall(r"^# Oljefilter BOSCH ([\d ]+)\s*$",text,re.M|re.I)
            price=unique(MONEY+r"\s*\ninkl\. moms",text)
            methods=[("pickup_point",unique(r"Utlämningsställen\s*"+MONEY,text)),
                     ("home",unique(r"Hemleverans\s*"+MONEY,text))]
        elif retailer=="Mekonomen":
            ids=re.findall(r"\*\*Artikelnummer\*\*:\s*15-([\d]+)",text)
            price=unique(MONEY+r"\s*\nPriser inkl\. moms",text)
            methods=[("store_pickup","0")] if "Fri frakt till butik" in text else [("",None)]
        else:
            ids=re.findall(r"Artikelnummer:\s*([\d ]+)\s*$",text,re.M)
            price=unique(MONEY+r"\s*\nPris inkl\. 25% moms",text)
            methods=[("",None)]
        if not ids or {normalize_id(i) for i in ids}!={normalize_id(product_id)} or price is None:
            continue
        if retailer=="Mekonomen" and not re.search(r"\*\*Tillverkare\*\*:\s*Bosch\b",text,re.I):
            continue
        if retailer=="Autodoc" and not re.search(r"Tillverkare:\s*BOSCH\b",text,re.I):
            continue
        stock=True if re.search(r"^I lager(?:\s*–[^\n]*)?\s*$",text,re.M) else None
        if re.search(r"^(Ej i lager|Slut i lager)\b",text,re.M|re.I):
            stock=None if stock else False
        for method,shipping in methods:
            rows.append(dict(product_id=product_id,retailer=retailer,listing_id=parsed.path,
                observed_at=stamp.isoformat(),price=price,currency="SEK",shipping=shipping,
                fees=None,in_stock=stock,vat_included=True,direct_verified=True,
                compatible=True,condition="new",url=url,delivery_method=method))
    return rows
