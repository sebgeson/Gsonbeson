"""Single-writer SQLite to Google Sheets sync; no new service dependencies."""
import json
import math
from datetime import datetime, timezone
from urllib.parse import quote
from providers.http_clients import SheetsClient

HEADERS = ["Observed UTC","Provider","Suite ID","Policy ID","Currency","Actual total cost","Cost / verified","EU coverage %","P95 seconds","Median seconds","Verified offers","Calls","Internal score","Run ID","Source"]
SOURCE = "SQLite provider_runs"
CAPACITY = 976

class ProviderSheets(SheetsClient):
    def read_history(self):
        return self.call("GET",quote("'Provider Analytics'!A24:O1000",safe="")+"?valueRenderOption=UNFORMATTED_VALUE").get("values",[])
    def write_history(self, first, rows):
        return self.call("PUT",quote(f"'Provider Analytics'!A{first}:O{first+len(rows)-1}",safe="")+"?valueInputOption=RAW",{"values":rows})

def number(v):
    if v is None:
        return ""
    if isinstance(v,bool):
        raise ValueError("Invalid number")
    n=float(v)
    if not math.isfinite(n) or n<0:
        raise ValueError("Invalid number")
    return n

def export_rows(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_runs'").fetchone():
        return []
    result=[]
    for rid,provider,suite,policy,observed,payload in db.execute("SELECT run_id,provider,suite_id,policy_id,observed,payload FROM provider_runs ORDER BY observed,run_id"):
        p=json.loads(payload)
        m=p["metrics"]
        e=p["evidence"]
        result.append([observed,provider,suite,policy,m.get("currency") or "",number(m.get("actual_total_cost")),number(m.get("cost_per_verified_offer")),number(e.get("eu_coverage")),number(m.get("p95_seconds")),number(m.get("median_seconds")),number(m.get("verified_offers")),number(m.get("calls")),number(p["evaluation"].get("score")),rid,SOURCE])
    return result

def index_history(history):
    if not history or history[0]!=HEADERS:
        raise ValueError("Dashboard header mismatch")
    index={}
    for row in history[1:]:
        if not any(v!="" for v in row):
            continue
        if len(row)<14 or not isinstance(row[13],str) or not row[13] or row[13] in index:
            raise ValueError("Missing or duplicate remote run ID")
        index[row[13]]=row+[""]*(15-len(row))
    return index

def sync(db, client, destination):
    if not destination:
        raise ValueError("Destination required")
    db.execute("CREATE TABLE IF NOT EXISTS provider_sync_log (observed TEXT, destination TEXT, status TEXT, exported INTEGER, skipped INTEGER, error_type TEXT)")
    db.commit()
    exported=skipped=0
    try:
        db.execute("BEGIN IMMEDIATE")
        rows=export_rows(db)
        history=client.read_history()
        existing=index_history(history)
        pending=[]
        for row in rows:
            if row[13] in existing:
                if existing[row[13]]!=row:
                    raise ValueError("Remote run content differs")
                skipped+=1
            else:
                pending.append(row)
        if len(history)-1+len(pending)>CAPACITY:
            raise ValueError("Dashboard capacity exceeded")
        if pending:
            client.write_history(24+len(history),pending)
            verified=index_history(client.read_history())
            if any(verified.get(row[13])!=row for row in pending):
                raise RuntimeError("Remote verification failed")
            exported=len(pending)
        db.execute("INSERT INTO provider_sync_log VALUES (?,?,?,?,?,?)",(datetime.now(timezone.utc).isoformat(),destination,"success",exported,skipped,None))
        db.commit()
        return {"exported":exported,"skipped":skipped}
    except Exception as exc:
        db.rollback()
        with db:
            db.execute("INSERT INTO provider_sync_log VALUES (?,?,?,?,?,?)",(datetime.now(timezone.utc).isoformat(),destination,"failed",exported,skipped,type(exc).__name__))
        raise
