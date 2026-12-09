"""Parse explicit product evidence; never infer tax, shipping or identity."""
import json
import re
from html.parser import HTMLParser
from src.offer_extraction import amount

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts=[]
        self.current=None
        self.meta={}
        self.visible=[]
        self.hidden=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="script" and a.get("type","").lower()=="application/ld+json":
            self.current=[]
        if tag in ("script","style"):
            self.hidden+=1
        if tag=="meta":
            key=a.get("property") or a.get("itemprop")
            if key and a.get("content"):
                self.meta.setdefault(key,set()).add(a["content"])
    def handle_endtag(self,tag):
        if tag=="script" and self.current is not None:
            self.scripts.append("".join(self.current))
            self.current=None
        if tag in ("script","style"):
            self.hidden=max(0,self.hidden-1)
    def handle_data(self,data):
        if self.current is not None:
            self.current.append(data)
        elif not self.hidden:
            self.visible.append(data)

def nodes(x):
    if isinstance(x,list):
        for item in x:
            yield from nodes(item)
    elif isinstance(x,dict):
        yield x
        yield from nodes(x.get("@graph",[]))

def typed(x,name):
    t=x.get("@type",[])
    return name in [v.rsplit("/",1)[-1] for v in ([t] if isinstance(t,str) else t if isinstance(t,list) else []) if isinstance(v,str)]

def pack(text):
    values=set()
    for pattern in (r"\b(\d+)\s*(?:pcs\b|pack\b|st\b)",r"\bpack of\s+(\d+)\b"):
        values.update(int(v) for v in re.findall(pattern,text,re.I))
    return next(iter(values)) if len(values)==1 and min(values)>0 else None

def identity_fields(p):
    from src.product_matching import gtin
    codes=[p[k] for k in ("gtin","gtin8","gtin12","gtin13","gtin14") if p.get(k) is not None]
    normalized=[gtin(v) for v in codes]
    brand=p.get("brand")
    if isinstance(brand,dict):
        brand=brand.get("name")
    offers=p.get("offers",[])
    if isinstance(offers,dict):
        offers=[offers]
    conditions=[p.get("itemCondition")]
    if isinstance(offers,list):
        conditions.extend(o.get("itemCondition") for o in offers if isinstance(o,dict))
    values={str(v).rsplit("/",1)[-1] for v in conditions if v is not None}
    condition={"NewCondition":"new","UsedCondition":"used","RefurbishedCondition":"refurbished","DamagedCondition":"damaged"}.get(next(iter(values))) if len(values)==1 else None
    return {"condition":condition,"gtin":normalized[0] if normalized and None not in normalized and len(set(normalized))==1 else None,
            "mpn":p.get("mpn"),"brand":brand,"pack_size":pack(str(p.get("name","")))}

def parse(row,case):
    raw=row.get("text","")
    if not isinstance(raw,str) or len(raw)>2_000_000:
        raise ValueError("Invalid page")
    page=Page()
    page.feed(raw)
    products=[]
    for script in page.scripts:
        try:
            products.extend(x for x in nodes(json.loads(script)) if typed(x,"Product"))
        except (ValueError,TypeError):
            continue
    expected=case.get("product_id")
    matching=[p for p in products if expected and expected in (p.get("mpn"),p.get("sku"),p.get("gtin"),p.get("gtin13"))]
    strict=any(case.get(k) is not None for k in ("gtin","mpn","brand"))
    if strict:
        from src.product_matching import match
        matching=[p for p in products if match(case,identity_fields(p))["matched"]]
    p=matching[0] if len(matching)==1 else {}
    offers=p.get("offers",[])
    if isinstance(offers,dict):
        offers=[offers]
    if not isinstance(offers,list):
        offers=[]
    offers=[o for o in offers if isinstance(o,dict) and typed(o,"Offer")]
    o=offers[0] if len(offers)==1 else {}
    def meta(*keys):
        values=set().union(*(page.meta.get(k,set()) for k in keys))
        return next(iter(values)) if len(values)==1 else None
    identity=(expected or case.get("gtin") or case.get("mpn")) if p else None
    if not strict and not products and expected and meta("mpn","product:retailer_item_id","sku")==expected:
        identity=expected
    name=p.get("name") or row.get("title") or ""
    quantity=pack(str(name))
    if quantity is None and not products:
        quantity=pack(" ".join(page.visible))
    required=case.get("pack_size")
    variant=str(quantity) if quantity is not None and (required is None or required==quantity) else None
    price=o.get("price") if o else (meta("product:price:amount","price") if identity and not products else None)
    currency=o.get("priceCurrency") if o else (meta("product:price:currency","priceCurrency") if identity and not products else None)
    if not currency or not identity or (required is not None and variant is None):
        price=None
    spec=o.get("priceSpecification")
    tax=spec.get("valueAddedTaxIncluded") if isinstance(spec,dict) and type(spec.get("valueAddedTaxIncluded")) is bool else None
    stock={"InStock":"in_stock","OutOfStock":"out_of_stock","PreOrder":"preorder"}.get(str(o.get("availability","")).rsplit("/",1)[-1])
    return {**(identity_fields(p) if p else {}),"product_id":identity,"variant":variant,"price":amount(price),"currency":currency,"vat_included":tax,"shipping":None,"stock":stock}
