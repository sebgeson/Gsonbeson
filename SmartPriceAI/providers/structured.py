"""Conservative structured extraction. Metadata is not checkout verification."""
import json
from html.parser import HTMLParser
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from urllib.parse import urlsplit
from providers.extract import HOSTS, extract as fallback
from src.validation import data_quality

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.parts=[]
        self.documents=[]
        self.meta={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="script" and a.get("type","").lower()=="application/ld+json":
            self.active=True
            self.parts=[]
        if tag=="meta" and a.get("content"):
            k=a.get("property") or a.get("name")
            if k:
                self.meta.setdefault(k,set()).add(a["content"])
    def handle_data(self,data):
        if self.active:
            self.parts.append(data)
    def handle_endtag(self,tag):
        if tag=="script" and self.active:
            self.active=False
            try:
                self.documents.append(json.loads("".join(self.parts)))
            except (ValueError,RecursionError):
                pass

def nodes(value,depth=0):
    if depth>20:
        return
    if isinstance(value,list):
        for v in value:
            yield from nodes(v,depth+1)
    elif isinstance(value,dict):
        yield value
        yield from nodes(value.get("@graph"),depth+1)

def typed(node,name):
    t=node.get("@type",[])
    return name in [str(x).rsplit("/",1)[-1] for x in (t if isinstance(t,list) else [t])]

def amount(value):
    try:
        n=Decimal(str(value))
        return str(n.normalize()) if n.is_finite() and n>0 else None
    except (InvalidOperation,ValueError):
        return None

def structured(results,product_id,*,observed_at=None,hosts=None):
    hosts=HOSTS if hosts is None else hosts
    stamp=observed_at or datetime.now(timezone.utc)
    if stamp.utcoffset() is None:
        raise ValueError("Timezone required")
    rows=[]
    for result in results:
        url=result.get("final_url") or result.get("url","")
        try:
            p=urlsplit(url)
            original=urlsplit(result.get("url",""))
            retailer=hosts.get(p.hostname)
            if not retailer or hosts.get(original.hostname)!=retailer or any(x.scheme!="https" or x.username or x.password or x.port not in (None,443) for x in (p,original)):
                continue
        except ValueError:
            continue
        parser=Metadata()
        html=result.get("html") or (result.get("text") if result.get("format")=="html" else "") or ""
        if isinstance(html,str) and len(html)<=5_000_000:
            parser.feed(html)
        docs=parser.documents
        if result.get("json_ld") is not None:
            docs=docs+[result["json_ld"]]
        candidates=[]
        products=[n for n in nodes(docs) if typed(n,"Product")]
        for n in products:
            ids=[str(n[k]) for k in ("gtin","gtin13","gtin14","mpn","sku") if n.get(k)]
            if product_id not in ids:
                continue
            offers=n.get("offers",[])
            for o in offers if isinstance(offers,list) else [offers]:
                if not isinstance(o,dict) or not typed(o,"Offer"):
                    continue
                price=amount(o.get("price"))
                currency=o.get("priceCurrency")
                if price is None or currency!="SEK":
                    continue
                stock={"InStock":True,"OutOfStock":False,"SoldOut":False}.get(str(o.get("availability","")).rsplit("/",1)[-1])
                condition={"NewCondition":"new","UsedCondition":"used"}.get(str(o.get("itemCondition","")).rsplit("/",1)[-1],"unknown")
                candidates.append(dict(price=price,currency=currency,in_stock=stock,condition=condition))
        prices=set(parser.meta.get("product:price:amount",set()))
        currencies=set(parser.meta.get("product:price:currency",set()))
        meta=result.get("page_metadata") or {}
        for group in ("other","og"):
            values=meta.get(group) or {}
            for field,target in (("product:price:amount",prices),("product:price:currency",currencies)):
                value=values.get(field)
                if isinstance(value,str):
                    target.add(value)
        if candidates:
            first=candidates[0]
            if any(c!=first for c in candidates) or (prices and {amount(v) for v in prices}!={first["price"]}) or (currencies and currencies!={first["currency"]}):
                continue
            reserve=fallback([result],product_id,observed_at=stamp)
            if reserve and any(amount(r["price"])!=first["price"] for r in reserve):
                continue
            base=dict(product_id=product_id,retailer=retailer,listing_id=p.path,
                observed_at=stamp.isoformat(),url=url,shipping=None,fees=None,
                vat_included=None,direct_verified=False,compatible=False,
                delivery_method="",extraction="json_ld",**first)
            base["quality"]=data_quality(base)
            rows.append(base)
        elif not products:
            for row in fallback([result],product_id,observed_at=stamp):
                if (prices and {amount(v) for v in prices}!={amount(row["price"])}) or (currencies and currencies!={row["currency"]}):
                    continue
                row["extraction"]="retailer_fallback"
                row["quality"]=data_quality(row)
                rows.append(row)
    return rows
