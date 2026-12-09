"""Read-only provider discovery. Source: Anchor Terminal (CC BY 4.0)."""
import argparse
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

BASE = "https://www.anchorterminal.com/api/v1/search"
QUERIES = ("web search", "web scraping", "browser automation", "shopping")
SOURCE = "Anchor Terminal (https://www.anchorterminal.com/)"

def search(query, limit=10):
    url = BASE + "?" + urlencode({"q": query, "limit": limit})
    with urlopen(url, timeout=30) as response:
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError("Registry response too large")
    return json.loads(raw)

def candidates(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("graded"), list):
        raise ValueError("Unexpected Anchor Terminal search schema")
    for group in ("graded", "indexed", "registry"):
        for item in payload.get(group, []):
            if not isinstance(item, dict):
                continue
            slug = item.get("slug") if group != "registry" else item.get("name")
            if not isinstance(slug, str) or not slug:
                continue
            from src.provider_evaluation import evaluate
            score = item.get("score") if group == "graded" else None
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
                score = None
            yield {"slug": slug, "name": item.get("title") or item.get("name"),
                   "score": score, "grade": item.get("grade") if score is not None else None,
                   "price": item.get("priceSummary"), "auth": item.get("auth"),
                   "kind": item.get("kind"), "summary": item.get("summary"),
                   "transports": item.get("transports"), "where": item.get("where"),
                   "source": SOURCE, "source_url": BASE,
                   "eu_coverage": "unverified", "status": "candidate",
                   "listing_type": group, "smartprice_evaluation": evaluate({})}

def discover(db, queries=QUERIES, fetch=search):
    rows = {}
    for query in queries:
        for row in candidates(fetch(query)):
            old = rows.get(row["slug"])
            if old is None or (old["score"] is None and row["score"] is not None):
                rows[row["slug"]] = row
    stamp = datetime.now(timezone.utc).isoformat()
    changes = []
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS anchor_history (slug TEXT, observed TEXT, data TEXT, PRIMARY KEY(slug, observed))")
        db.execute("BEGIN IMMEDIATE")
        latest = db.execute("SELECT max(observed) FROM anchor_history").fetchone()[0]
        if latest and stamp <= latest:
            stamp = (datetime.fromisoformat(latest) + timedelta(microseconds=1)).isoformat()
        for slug, row in rows.items():
            previous = db.execute("SELECT data FROM anchor_history WHERE slug=? ORDER BY observed DESC LIMIT 1", (slug,)).fetchone()
            data = json.dumps(row, sort_keys=True)
            if previous is None or previous[0] != data:
                changes.append({"slug": slug, "change": "new" if previous is None else "updated"})
                db.execute("INSERT INTO anchor_history VALUES (?, ?, ?)", (slug, stamp, data))
    return {"source": SOURCE, "observed": stamp, "changes": changes, "candidates": rank(rows.values())}

def rank(rows):
    return sorted(rows, key=lambda r: (r["score"] is None, -(r["score"] or 0), r["slug"]))

def report(db):
    rows = db.execute("SELECT h.data FROM anchor_history h WHERE h.observed=(SELECT max(i.observed) FROM anchor_history i WHERE i.slug=h.slug)")
    return {"source": SOURCE, "candidates": rank(json.loads(r[0]) for r in rows)}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["discover", "report"])
    p.add_argument("--db", default=str(Path.home()/".smartprice"/"anchor.db"))
    args = p.parse_args(argv)
    path = Path(args.db).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    try:
        result = discover(db) if args.action == "discover" else report(db)
        print(json.dumps(result, ensure_ascii=True))
    finally:
        db.close()

if __name__ == "__main__":
    main()
