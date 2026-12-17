"""Public catalog discovery only. Never fetch carts, prices, or customer data."""
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
import json
import re
from time import monotonic
from urllib.parse import unquote, urlsplit, urlunsplit

from examples.manual_basket import normalize_basket, shops_for
from providers.fallback import search_queries
from providers.http_clients import APIError, TinyFishClient, request_json

MAX_QUERIES = 20
MAX_HITS = 3
MAX_AGE = timedelta(hours=24)
STATUSES = frozenset(("found", "no_match", "provider_error", "rate_limited",
                      "provider_unavailable", "budget_reached", "not_configured"))
KINDS = frozenset(("direct_candidate", "page_mention"))


def signed_scope(basket):
    basket = normalize_basket(basket)
    return sha256(json.dumps(basket, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def pairs(basket):
    return [(shop, sku, item["brand"]) for sku, item in basket["items"].items()
            for shop in shops_for(basket)]


def _safe_url(value, merchant):
    if (not isinstance(value, str) or not 1 <= len(value) <= 450
        or re.search(r"[\x00-\x20\x7f\\]", value)):
        return None
    if not value.startswith(("https://", "http://")):
        if ":" in value.split("/", 1)[0] or value.startswith("/"):
            return None
        value = "https://" + value
    try:
        urr = urlsplit(value)
        if urr.scheme != "https" or urr.netloc.lower() not in (merchant, "www." + merchant):
            return None
    except ValueError:
        return None
    path = unquote(urr.path)
    if (not path.startswith("/") or path.startswith("//") or path in ("/", "")
        or re.search(r"[\x00-\x1f\x7f\\]", path)
        or any(part in (".", "..") for part in path.split("/"))
        or re.search(r"(?i)(?:^|/)(?:kassa|cart|checkout|login|search|sok|konto)(?:/|$)", path)):
        return None
    # Public links only. Remove tracking, session parameters and fragments.
    return urlunsplit(("https", urr.netloc.lower(), urr.path, "", ""))


def _mention(term, content, *, sku=False):
    boundary = r"[\w./-]" if sku else r"\w"
    return re.search(rf"(?<!{boundary}){re.escape(term)}(?!{boundary})", content, re.I) is not None


def select_hits(response, merchant, sku, brand):
    if not isinstance(response, dict) or not isinstance(response.get("results"), list) or response.get("error"):
        raise ValueError("Unexpected search response")
    hits = {}
    for entry in response["results"][:30]:
        if not isinstance(entry, dict):
            continue
        url = _safe_url(entry.get("url"), merchant)
        if not url:
            continue
        title, snippet = (entry.get(key, "") for key in ("title", "snippet"))
        title, snippet = [value[:4000] if isinstance(value, str) else "" for value in (title, snippet)]
        path = unquote(urlsplit(url).path)
        aliases = {sku.casefold()}
        if merchant == "mekanika.se" and sku.isascii() and sku.isdecimal():
            aliases.add(f"gl-{sku}")
        slug = path.rstrip("/").rsplit("/", 1)[-1].casefold()
        slug_brand = "-".join(brand.casefold().split())
        direct = (slug in aliases or slug.removeprefix(slug_brand + "-") in aliases
                  or any(_mention(item, title, sku=True) for item in aliases))
        if not (_mention(brand, f"{title}\n{snippet}\n{path}") or slug.startswith(slug_brand + "-")):
            continue
        if not direct:
            # A different product page may merely list this SKU as an accessory
            # or box contents. Keep only the weaker, non-product page mention.
            if (path.startswith(("/produkt/", "/sv/bildelar/"))
                or not any(_mention(item, snippet, sku=True) for item in aliases)):
                continue
        kind = "direct_candidate" if direct else "page_mention"
        if url not in hits or direct:
            hits[url] = {"url": url, "kind": kind}
    return sorted(hits.values(), key=lambda hit: hit["kind"] != "direct_candidate")[:MAX_HITS]


def discover(basket, search=None, *, clock=None, timer=monotonic):
    basket = normalize_basket(basket)
    clock = clock or (lambda: datetime.now(timezone.utc))
    checked = clock()
    started = timer()
    outcomes, calls, stopped = [], 0, None
    for merchant, sku, brand in pairs(basket):
        hits = []
        if search is None:
            status = "not_configured"
        elif stopped:
            status = stopped
        elif calls >= MAX_QUERIES or timer() - started >= 24:
            status = "budget_reached"
        else:
            calls += 1
            query = search_queries(brand, sku, merchant)[0]
            try:
                hits = select_hits(search(query), merchant, sku, brand)
                status = "found" if hits else "no_match"
            except APIError as exc:
                status = {401:"provider_unavailable", 403:"provider_unavailable",
                          402:"provider_unavailable", 429:"rate_limited"}.get(exc.status, "provider_error")
                if status in ("provider_unavailable", "rate_limited"):
                    stopped = status
            except (OSError, ValueError, TypeError):
                status = "provider_error"
        outcomes.append({"merchant": merchant, "article": sku, "status": status, "hits": hits})
    return {"scope": signed_scope(basket), "observed": checked.isoformat(), "rows": outcomes,
            "source": "tinysearch"}


def search_client():
    try:
        return TinyFishClient(transport=partial(request_json, timeout=6)).search
    except ValueError:
        return None


def checked_snapshot(data, basket, *, now):
    """Validate local saved links again before allowing them into the view."""
    basket = normalize_basket(basket)
    required = {"scope", "observed", "rows", "source"}
    if not isinstance(data, dict) or set(data) != required or data["source"] != "tinysearch":
        raise ValueError("Invalid catalog snapshot")
    if data["scope"] != signed_scope(basket):
        return {"state": "scope_changed", "rows": []}
    stamp = datetime.fromisoformat(data["observed"])
    if stamp.tzinfo is None or not timedelta(0) <= now - stamp <= MAX_AGE:
        return {"state": "stale", "rows": []}
    expected = {(shop, sku):brand for shop, sku, brand in pairs(basket)}
    if not isinstance(data["rows"], list) or len(data["rows"]) != len(expected):
        raise ValueError("Invalid catalog rows")
    output = []
    for row in data["rows"]:
        if not isinstance(row, dict) or set(row) != {"merchant", "article", "status", "hits"}:
            raise ValueError("Invalid catalog row")
        key = (row["merchant"], row["article"])
        brand = expected.pop(key, None)
        hits, status = row["hits"], row["status"]
        if (brand is None or status not in STATUSES or not isinstance(hits, list) or len(hits) > MAX_HITS
            or (status == "found") != bool(hits)):
            raise ValueError("Invalid catalog scope or status")
        for hit in hits:
            if (not isinstance(hit, dict) or set(hit) != {"url", "kind"}
                or hit["kind"] not in KINDS or not isinstance(hit["url"], str) or _safe_url(hit["url"], key[0]) != hit["url"]):
                raise ValueError("Invalid catalog URL")
        output.append({**row, "brand": brand})
    return {"state": "catalog_only", "source": "tinysearch", "observed": stamp.isoformat(),
            "rows": output}
