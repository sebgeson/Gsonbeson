"""Benchmark runner. No provider activation, purchases or implicit paid calls."""
from time import monotonic
from decimal import Decimal, InvalidOperation
from src.provider_evaluation import evaluate

def run(cases, fetch, *, max_calls=20, clock=monotonic):
    if not 1 <= max_calls <= 100 or len(cases) > max_calls or not cases:
        raise ValueError("Invalid benchmark call budget")
    observations = []
    for case in cases:
        start = clock()
        try:
            result = fetch(case)
            if not isinstance(result, dict):
                raise ValueError("Invalid provider result")
            ok = True
        except (OSError, ValueError, RuntimeError):
            result, ok = {}, False
        elapsed = max(0, clock()-start)
        row = {"case_id": case["id"], "success": ok, "latency_seconds": elapsed}
        for field in ("product_id", "price", "shipping"):
            expected = case.get(field)
            actual = result.get(field)
            if expected is None:
                match = None
            elif field == "product_id":
                match = ok and actual == expected
            else:
                try:
                    a, b = Decimal(str(actual)), Decimal(str(expected))
                    match = ok and a.is_finite() and b.is_finite() and a >= 0 and b >= 0 and a == b and result.get("currency") == case.get("currency") and bool(case.get("currency"))
                except InvalidOperation:
                    match = False
            row[field+"_match"] = match
        observations.append(row)
    evidence = {"reliability": 100*sum(r["success"] for r in observations)/len(observations)}
    for field, criterion in (("product_id","product_accuracy"),("price","price_accuracy"),("shipping","shipping_accuracy")):
        values = [r[field+"_match"] for r in observations if r[field+"_match"] is not None]
        if values:
            evidence[criterion] = 100*sum(values)/len(values)
    return {"observations": observations, "calls": len(observations),
            "evidence": evidence, "evaluation": evaluate(evidence),
            "mean_latency_seconds": sum(r["latency_seconds"] for r in observations)/len(observations)}


def run_and_store(cases, fetch, *, db, provider, suite_id, policy_id,
                  countries, currency, cost_target, latency_target,
                  sync_client=None, destination=None, max_calls=20):
    """Persist completed benchmark; optional export never repeats provider calls."""
    import sqlite3
    from src.provider_performance import summarize, store
    countries = tuple(countries)
    if any(c.get("country") not in countries for c in cases):
        raise ValueError("Case outside country scope")
    result = run(cases, fetch, max_calls=max_calls)
    rows = []
    for case, observation in zip(cases, result["observations"]):
        rows.append({**observation, "country":case["country"],
                     "verified_offer":all(observation[k] is True for k in
                         ("product_id_match","price_match","shipping_match"))})
    metrics = summarize(rows,countries=countries,currency=currency,
                        cost_target=cost_target,latency_target=latency_target)
    evidence = {**result["evidence"],**metrics["evidence"]}
    run_id = store(db,provider,suite_id,policy_id,evidence,metrics)
    result.update(run_id=run_id,metrics=metrics,evidence=evidence,evaluation=evaluate(evidence))
    if sync_client is not None:
        from src.provider_sync import sync
        try:
            result["sync"] = sync(db,sync_client,destination)
        except (RuntimeError,ValueError,OSError,sqlite3.Error) as exc:
            result["sync"] = {"status":"failed","error_type":type(exc).__name__}
    return result
