from decimal import Decimal

WEIGHTS = {"quality":35,"price":30,"compatibility":15,"retailer":10,"delivery":5,"warranty_returns":5}

def weighted_score(scores, irrelevant=()):
    if not set(irrelevant) <= set(WEIGHTS):
        raise ValueError("Unknown criterion")
    active = {k:v for k,v in WEIGHTS.items() if k not in irrelevant}
    if not active or any(scores.get(k) is None for k in active):
        return None
    values = {k:Decimal(str(scores[k])) for k in active}
    if any(not v.is_finite() or not 0 <= v <= 100 for v in values.values()):
        raise ValueError("Score outside 0-100")
    return sum(values[k]*w for k,w in active.items()) / sum(active.values())
