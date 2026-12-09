"""Route only explicitly approved providers with comparable verified scores."""
from decimal import Decimal
from src.provider_performance import nonnegative

def route(providers, fetch, *, budget, currency, minimum_score=70):
    remaining=nonnegative(budget)
    threshold=nonnegative(minimum_score)
    if threshold>100 or not currency:
        raise ValueError("Invalid routing policy")
    eligible=[]
    for p in providers:
        if p.get("approved") is not True or p.get("available") is not True or p.get("currency")!=currency or p.get("score") is None or p.get("max_cost") is None:
            continue
        score=nonnegative(p["score"])
        cost=nonnegative(p["max_cost"])
        if threshold<=score<=100:
            eligible.append((score,cost,p["id"]))
    attempts=[]
    for score,cost,pid in sorted(eligible,key=lambda x:(-x[0],x[1],x[2])):
        if cost>remaining:
            continue
        remaining-=cost
        try:
            result=fetch(pid)
        except (OSError,RuntimeError,ValueError):
            attempts.append({"provider":pid,"status":"failed"})
            continue
        attempts.append({"provider":pid,"status":"returned"})
        if isinstance(result,dict) and result.get("verified") is True:
            return {"provider":pid,"result":result,"attempts":attempts,"reserved_cost":str(nonnegative(budget)-remaining)}
    return {"provider":None,"attempts":attempts,"reserved_cost":str(nonnegative(budget)-remaining)}
