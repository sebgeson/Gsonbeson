"""Read-only TinyFish adapter. Parser and independent reference are explicit dependencies."""
from urllib.parse import urlsplit
from datetime import datetime, timezone
from src.offer_extraction import amount

def tinyfish_fetch(client, parser=None, allowed_hosts=(), raw_reader=None):
    if parser is None:
        from src.automatic_offer_parser import parse
        parser=parse
    hosts=frozenset(allowed_hosts)
    def allowed(url):
        p=urlsplit(url)
        return p.scheme=="https" and p.hostname in hosts and not p.username and not p.password
    def fetch(provider, case):
        if provider!="tinyfish":
            raise ValueError("Unsupported provider")
        url=case["offer_url"]
        if not allowed(url):
            raise ValueError("Unapproved source")
        response=client.fetch([url])
        rows=response.get("results",[])
        if len(rows)!=1 or response.get("errors"):
            raise ValueError("Page fetch failed")
        row=rows[0]
        final=row.get("final_url") or row.get("url")
        if row.get("url")!=url or not final or not allowed(final) or not isinstance(row.get("text"),str):
            raise ValueError("Unexpected page response")
        data=parser(row,case)
        if raw_reader is not None and (data.get("price") is None or data.get("product_id") is None):
            try:
                alternative=parser({**row,"text":raw_reader(final,allowed_hosts=hosts)},case)
                if alternative.get("product_id")==case.get("product_id") and alternative.get("price") is not None:
                    data=alternative
            except (OSError,ValueError):
                pass
        return {"data":data,"source_url":final,"observed":datetime.now(timezone.utc).isoformat()}
    return fetch

def reference_verifier(references):
    """References must be independently collected, reviewed and current by caller."""
    def verify(case, offer):
        ref=references.get(case["id"])
        if not ref or ref.get("reviewed") is not True or not ref.get("source_url") or ref["source_url"]==offer.get("source_url"):
            return False
        for key in ("product_id","variant","currency","stock"):
            if not ref.get(key) or ref[key]!=offer.get(key):
                return False
        if ref.get("vat_included") is not True or offer.get("vat_included") is not True:
            return False
        for key in ("price","shipping","total"):
            if ref.get(key) is None or offer.get(key) is None:
                return False
            from decimal import Decimal
            if Decimal(amount(ref[key]))!=Decimal(amount(offer[key])):
                return False
        return True
    return verify
