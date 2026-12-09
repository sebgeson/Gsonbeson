"""Performance metrics for explicitly scoped benchmark runs."""
import json
import math
from decimal import Decimal
from datetime import datetime, timezone
from statistics import median
from uuid import uuid4
from src.provider_evaluation import evaluate

EU = frozenset("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())

def nonnegative(value):
    if isinstance(value, bool):
        raise ValueError("Boolean is not a measurement")
    n = Decimal(str(value))
    if not n.is_finite() or n < 0:
        raise ValueError("Invalid measurement")
    return n

def summarize(observations, *, countries, currency, cost_target, latency_target):
    rows = list(observations)
    scope = set(countries)
    if not rows or not scope or not scope <= EU or not currency:
        raise ValueError("Invalid benchmark scope")
    ct, lt = nonnegative(cost_target), nonnegative(latency_target)
    if not ct or not lt:
        raise ValueError("Targets must be positive")
    if any(r.get("country") not in scope for r in rows):
        raise ValueError("Observation outside scope")
    tested = {r["country"] for r in rows}
    verified = [r for r in rows if r.get("verified_offer") is True and r.get("success") is True]
    covered = {r["country"] for r in verified}
    durations = sorted(float(nonnegative(r["latency_seconds"])) for r in rows if r.get("latency_seconds") is not None)
    if any(not math.isfinite(x) for x in durations):
        raise ValueError("Invalid latency")
    p95 = durations[math.ceil(.95*len(durations))-1] if durations else None
    complete_cost = all(r.get("cost") is not None and r.get("cost_kind")=="actual" and r.get("cost_currency")==currency for r in rows)
    total = sum((nonnegative(r["cost"]) for r in rows), Decimal(0)) if complete_cost else None
    unit = total/len(verified) if total is not None and verified else None
    evidence = {}
    if tested == scope:
        evidence["eu_coverage"] = 100*len(covered)/len(scope)
    if unit is not None:
        evidence["cost_efficiency"] = float(min(Decimal(100),100*ct/unit)) if unit else 100
    elif total is not None and not verified:
        evidence["cost_efficiency"] = 0
    if len(durations)==len(rows):
        evidence["latency"] = min(100,100*float(lt)/p95) if p95 else 100
    return {"calls":len(rows),"verified_offers":len(verified),"tested_countries":sorted(tested),
            "covered_countries":sorted(covered),"scope_countries":sorted(scope),
            "currency":currency,"actual_total_cost":str(total) if total is not None else None,
            "cost_per_verified_offer":str(unit) if unit is not None else None,
            "median_seconds":median(durations) if durations else None,"p95_seconds":p95,
            "evidence":evidence}

def store(db, provider, suite_id, policy_id, evidence, metrics, *, sync_client=None, destination=None):
    if not all(isinstance(v,str) and v.strip() for v in (provider,suite_id,policy_id)):
        raise ValueError("Missing comparison identity")
    result = evaluate(evidence)
    run_id = uuid4().hex
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS provider_runs (run_id TEXT PRIMARY KEY, provider TEXT NOT NULL, suite_id TEXT NOT NULL, policy_id TEXT NOT NULL, observed TEXT NOT NULL, payload TEXT NOT NULL)")
        db.execute("INSERT INTO provider_runs VALUES (?,?,?,?,?,?)",
                   (run_id,provider,suite_id,policy_id,datetime.now(timezone.utc).isoformat(),
                    json.dumps({"evaluation":result,"metrics":metrics,"evidence":evidence},allow_nan=False)))
    if sync_client is not None:
        from src.provider_sync import sync
        sync(db, sync_client, destination)
    return run_id

def ranking(db, suite_id, policy_id):
    rows = db.execute("SELECT provider,run_id,observed,payload FROM provider_runs WHERE suite_id=? AND policy_id=? ORDER BY observed DESC,rowid DESC",(suite_id,policy_id))
    latest = {}
    for provider,run_id,observed,payload in rows:
        if provider not in latest:
            latest[provider] = {"provider":provider,"run_id":run_id,"observed":observed,**json.loads(payload)}
    return sorted(latest.values(),key=lambda r:(r["evaluation"]["score"] is None,-(r["evaluation"]["score"] or 0),r["provider"]))
