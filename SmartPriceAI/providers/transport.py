"""Dependency-injected search transport; credentials remain outside this package."""
from providers.fallback import search_queries

def discover(search, brand, article_id, retailer_domain):
    errors = []
    for query in search_queries(brand, article_id, retailer_domain):
        try:
            rows = search(query)
            if rows:
                return {"candidates": rows, "errors": errors, "verified": False}
        except (TimeoutError, ConnectionError) as exc:
            errors.append(type(exc).__name__)
    return {"candidates": [], "errors": errors, "verified": False}
