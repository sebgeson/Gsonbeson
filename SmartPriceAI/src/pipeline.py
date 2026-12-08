"""Single-writer orchestration with injected collection and Sheets transports."""
from datetime import datetime
from decimal import Decimal
from providers.tinyfish import normalize
from src.engine import rank
from src.sheets import HEADERS, export_observations
from src.export import sheet_rows

def payload(row):
    return sheet_rows([row])[1] + [str(row.get("delivery_method") or "")]

def key(values):
    return tuple(str(v).upper() if isinstance(v,bool) else str(v) if v is not None else "" for v in values)

def run_pipeline(collect, history, read_rows, append_raw, product_id):
    rows = list(collect())
    accepted, rejected = [], []
    for row in rows:
        try:
            if row.get("product_id") != product_id:
                raise ValueError("product mismatch")
            stamp = datetime.fromisoformat(row["observed_at"])
            if stamp.utcoffset() is None:
                raise ValueError("timezone required")
            offer = normalize(row, product_id)
            if not offer.price.is_finite() or offer.price <= 0:
                raise ValueError("invalid price")
            history.add(row["retailer"],row["listing_id"],stamp,row)
            accepted.append(row)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            rejected.append(str(exc))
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
        if not state["conflict"]:
            latest.append(normalize(state["observations"][0],product_id))
    return {"exported":exported,"rejected":rejected,"ranking":rank(latest,product_id)}
