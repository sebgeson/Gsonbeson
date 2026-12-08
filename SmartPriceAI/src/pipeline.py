"""Single-writer orchestration with injected collection and Sheets transports."""
from datetime import datetime, timezone, timedelta
import json
from decimal import Decimal
from providers.tinyfish import normalize
from src.engine import rank
from src.sheets import HEADERS, export_observations
from src.export import sheet_rows

def payload(row):
    return sheet_rows([row])[1] + [str(row.get("delivery_method") or "")]

def key(values):
    values = list(values) + [""] * max(0, len(HEADERS)-len(values))
    result = []
    for i,v in enumerate(values):
        s = "" if v is None else str(v)
        if i in (3,5,6) and s:
            try:
                n = Decimal(s)
                if n.is_finite():
                    s = str(n.normalize())
            except ArithmeticError:
                pass
        if i in (7,8,9):
            s = s.upper()
        result.append(s)
    return tuple(result)

def run_pipeline(collect, history, read_rows, append_raw, product_id, *, now=None, max_age=timedelta(days=1), delivery_method="", outbox=None):
    if outbox is not None and outbox.db is not history.db:
        raise ValueError("Outbox and history must share connection")
    rows = list(collect())
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None or max_age < timedelta(0):
        raise ValueError("Invalid freshness policy")
    accepted, rejected = [], []
    for row in rows:
        try:
            if row.get("product_id") != product_id:
                raise ValueError("product mismatch")
            stamp = datetime.fromisoformat(row["observed_at"])
            if stamp.utcoffset() is None or not timedelta(0) <= now-stamp <= max_age:
                raise ValueError("invalid observation time")
            row = dict(row)
            row["observed_at"] = stamp.astimezone(timezone.utc).isoformat()
            if not isinstance(row["listing_id"],str) or not row["listing_id"].strip():
                raise ValueError("listing identity required")
            row["listing_id"] = json.dumps([row["listing_id"],row.get("delivery_method") or ""])
            offer = normalize(row, product_id)
            if not offer.price.is_finite() or offer.price <= 0:
                raise ValueError("invalid price")
            if outbox is None:
                history.add(row["retailer"],row["listing_id"],stamp,row)
            else:
                with history.db:
                    history.add(row["retailer"],row["listing_id"],stamp,row,commit=False)
                    outbox.enqueue(payload(row))
            accepted.append(row)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            rejected.append(str(exc))
    if outbox is not None:
        exported = outbox.drain(read_rows,append_raw)
    else:
        snapshot = read_rows()
        if not snapshot or tuple(snapshot[0]) != HEADERS:
            raise ValueError("Unexpected observation schema")
        seen = {key(v) for v in snapshot[1:]}
        pending = []
        for row in accepted:
            k = key(payload(row))
            if k not in seen:
                pending.append(row)
                seen.add(k)
        # No blind retry: after ambiguous failure rerun and reread destination.
        exported = export_observations(pending,lambda:snapshot[0],append_raw)
        actual = read_rows()
        if not actual or tuple(actual[0]) != HEADERS:
            raise ValueError("Schema changed during export")
        if not {key(payload(r)) for r in pending} <= {key(v) for v in actual[1:]}:
            raise RuntimeError("Export readback mismatch")
    latest = []
    for retailer, listing in dict.fromkeys((r["retailer"],r["listing_id"]) for r in accepted):
        state = history.latest(retailer,listing)
        if not state["conflict"] and timedelta(0) <= now-datetime.fromisoformat(state["observed_at"]) <= max_age:
            row = state["observations"][0]
            if (row.get("delivery_method") or "") == delivery_method:
                latest.append(normalize(row,product_id))
    return {"exported":exported,"rejected":rejected,"ranking":rank(latest,product_id)}
