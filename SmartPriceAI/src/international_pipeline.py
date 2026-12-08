"""Destination-aware pipeline; explicit checkout evidence required for ranking."""
import json
import csv
from dataclasses import asdict
from datetime import date
from decimal import Decimal
from providers.ecb import fetch_rates
from src.international import Charge, Quote, compare_quotes
from src.export import safe_cell

def decode_quote(row):
    data=dict(row)
    data["observed_on"]=date.fromisoformat(data["observed_on"])
    for k in ("product","shipping","fees","import_charges"):
        c=data[k]
        if c is not None:
            data[k]=Charge(Decimal(str(c["amount"])),c["currency"],c["vat_included"],
                           None if c.get("vat_rate") is None else Decimal(str(c["vat_rate"])))
    return Quote(**data)

def run_international(fish, urls, product_id, destination, method, evidence, *, rates_loader=fetch_rates, as_of=None, export_path=None, db=None, queue=None):
    # Evidence is independently reviewed checkout data, not inferred from page metadata.
    urls=list(dict.fromkeys(urls))
    if not urls:
        raise ValueError("URLs required")
    response=fish.fetch(urls)
    results=response.get("results",[])
    blocked={e.get("url") for e in response.get("errors",[])}
    reached={r.get("url") for r in results if r.get("text") or r.get("html") or r.get("json_ld")}
    quotes=[decode_quote(r) for r in evidence if r.get("source") in reached-blocked]
    rates=rates_loader()
    result=compare_quotes(quotes,rates,destination,product_id,method,as_of or date.today())
    result["unconfirmed_sources"]=sorted(set(urls)-{q.source for q in quotes})
    result["quotes"]=[asdict(q) for q in quotes]
    result["rates"]={k:asdict(v) for k,v in rates.items()}
    if db is not None:
        from src.international_store import store_quotes
        store_quotes(db,quotes,rates,as_of or date.today(),queue)
    if export_path:
        # Exclusive creation prevents accidental overwrite; preserve original components.
        with open(export_path,"x",encoding="utf-8",newline="") as f:
            writer=csv.writer(f)
            writer.writerow(["destination","product_id","retailer","source","quote_json","rates_json"])
            for q in quotes:
                writer.writerow([safe_cell(v) for v in (q.destination,q.product_id,q.retailer,q.source,json.dumps(asdict(q),default=str,sort_keys=True),json.dumps(result["rates"],default=str,sort_keys=True))])
    return result
