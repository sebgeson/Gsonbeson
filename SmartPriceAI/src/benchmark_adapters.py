"""Read-only probes; TinyFish client must be explicitly supplied by caller."""
import re
from time import monotonic
from src.anchor_registry import search, candidates

def _tokens(value):
    return re.findall(r"[a-z0-9]+", str(value).lower())

def tinyfish_probe(client, case):
    start = monotonic()
    payload = client.search(case["query"])
    rows = payload.get("results")
    if not isinstance(rows, list):
        raise ValueError("Unexpected search response")
    expected = _tokens(case.get("product_id") or "")
    # Candidate retrieval only: text match is not verified product identity.
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        tokens = _tokens(str(row.get("title",""))+" "+str(row.get("snippet","")))
        if expected and any(tokens[i:i+len(expected)] == expected for i in range(len(tokens))):
            matches.append(row.get("url"))
    return {"case_id":case["id"],"candidate_matches":matches,
            "result_count":len(rows),"latency_seconds":monotonic()-start,
            "product_id":None,"price":None,"shipping":None}

def anchor_probe(query, fetch=search):
    start = monotonic()
    rows = list(candidates(fetch(query)))
    return {"query":query,"count":len(rows),
            "graded_count":sum(r["score"] is not None for r in rows),
            "unique_count":len({r["slug"] for r in rows}),
            "latency_seconds":monotonic()-start,
            "source":"https://www.anchorterminal.com/"}
