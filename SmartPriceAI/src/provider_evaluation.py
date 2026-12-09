"""Independent SmartPrice benchmark; unknown evidence never becomes a score."""
import math

WEIGHTS = {"product_accuracy":25,"price_accuracy":25,"eu_coverage":15,
           "shipping_accuracy":10,"reliability":10,"cost_efficiency":10,"latency":5}

def evaluate(evidence):
    if not isinstance(evidence, dict) or set(evidence)-set(WEIGHTS):
        raise ValueError("Invalid benchmark criteria")
    known = {}
    for key, value in evidence.items():
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0 <= value <= 100:
            raise ValueError("Invalid benchmark score")
        known[key] = value
    coverage = sum(WEIGHTS[k] for k in known)
    return {"score": sum(known[k]*WEIGHTS[k] for k in known)/100 if coverage == 100 else None,
            "coverage": coverage, "missing": sorted(set(WEIGHTS)-set(known)),
            "status": "evaluated" if coverage == 100 else "insufficient_evidence",
            "activation": "manual_approval_required"}
