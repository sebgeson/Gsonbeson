"""International history and destination-scoped durable export."""
import json
import hashlib
from datetime import datetime, timezone
from dataclasses import asdict
from src.outbox import Outbox
from src.international import compare_quotes

HEADERS=tuple("observation_id observed_at product_id retailer dispatch_country destination delivery_method currency product_price vat_included vat_rate shipping fees import_charges exchange_rate exchange_date total_sek in_stock verified source_url quote_json rates_json".split())

def canonical(value):
    return json.dumps(value,default=str,sort_keys=True,allow_nan=False,separators=(",",":"))

def queue_for(db,destination):
    return Outbox(db,destination,headers=HEADERS,identity=lambda r:r[0],table="international_export_queue")

def store_quotes(db,quotes,rates,as_of,queue=None):
    if queue is not None and queue.db is not db:
        raise ValueError("Queue must share database")
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS international_observations (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        for q in quotes:
            currencies={c.currency for c in (q.product,q.shipping,q.fees,q.import_charges) if c is not None}
            used={k:asdict(rates[k]) for k in sorted(currencies) if k in rates}
            original=canonical(asdict(q))
            fx=canonical(used)
            identity=hashlib.sha256(canonical([original,fx]).encode()).hexdigest()
            ranking=compare_quotes([q],rates,q.destination,q.product_id,q.delivery_method,as_of,condition=q.condition)["ranking"]
            total=str(ranking[0][1]) if ranking else ""
            p=q.product
            r=rates.get(p.currency) if p else None
            def charge(c):
                return str(c.amount) if c is not None and p is not None and c.currency==p.currency else ""
            row=[identity,datetime.now(timezone.utc).isoformat(),q.product_id,q.retailer,q.dispatch_country,q.destination,q.delivery_method,p.currency if p else "",charge(p),p.vat_included if p and p.vat_included is not None else "",str(p.vat_rate) if p and p.vat_rate is not None else "",charge(q.shipping),charge(q.fees),charge(q.import_charges),str(r.sek_per_unit) if r else "",str(r.observed_on) if r else "",total,q.in_stock,bool(ranking),q.source,original,fx]
            db.execute("INSERT OR IGNORE INTO international_observations VALUES (?,?)",(identity,canonical(row)))
            saved=json.loads(db.execute("SELECT payload FROM international_observations WHERE id=?",(identity,)).fetchone()[0])
            if queue is not None:
                queue.enqueue(saved)
