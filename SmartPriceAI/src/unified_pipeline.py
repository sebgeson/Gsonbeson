"""Explicitly configured pipeline; no implicit network or provider activation."""
from src.provider_router import route
from src.offer_extraction import extract
from src.provider_benchmark import run_and_store

def execute(cases, providers, fetch, verify, *, db, suite_id, policy_id,
            countries, currency, budget, cost_target, latency_target,
            minimum_score=70, sync_client=None, destination=None, strict_identity=False):
    from decimal import Decimal
    from src.provider_performance import nonnegative
    cases=list(cases)
    countries=tuple(countries)
    from src.provider_performance import EU
    if not countries or not set(countries)<=EU or not currency or nonnegative(cost_target)==0 or nonnegative(latency_target)==0:
        raise ValueError("Invalid benchmark policy")
    if not all(isinstance(v,str) and v.strip() for v in (suite_id,policy_id)):
        raise ValueError("Missing benchmark identity")
    providers=list(providers)
    if len({p["id"] for p in providers})!=len(providers):
        raise ValueError("Duplicate provider")
    remaining=nonnegative(budget)
    decisions=[]
    def collect(case):
        nonlocal remaining
        def attempt(pid):
            raw=fetch(pid,case)
            offer=extract(raw["data"],source_url=raw["source_url"],observed=raw["observed"])
            if strict_identity:
                from src.product_matching import match
                offer["identity_match"]=match(case,raw["data"])
            offer["verified"]=(not strict_identity or offer["identity_match"]["matched"]) and (offer["total"] is not None and offer["currency"]==currency and verify(case,offer) is True)
            return offer
        decision=route(providers,attempt,budget=remaining,currency=currency,minimum_score=minimum_score)
        remaining-=Decimal(decision["reserved_cost"])
        decisions.append({"case_id":case["id"],**decision})
        if decision["provider"] is None:
            raise RuntimeError("No verified offer")
        return decision["result"]
    result=run_and_store(cases,collect,db=db,provider="unified-router",
        suite_id=suite_id,policy_id=policy_id,countries=countries,currency=currency,
        cost_target=cost_target,latency_target=latency_target,
        sync_client=sync_client,destination=destination)
    return {**result,"decisions":decisions,"reserved_cost":str(nonnegative(budget)-remaining)}
