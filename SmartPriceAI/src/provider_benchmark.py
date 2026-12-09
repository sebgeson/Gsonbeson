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
