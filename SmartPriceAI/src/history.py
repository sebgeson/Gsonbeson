"""Local append-only observation history; never substitute old prices for new ones."""
import sqlite3
import json
from datetime import datetime, timezone

class History:
    def __init__(self, connection):
        self.db = connection
        self.db.execute("""CREATE TABLE IF NOT EXISTS observations (
            retailer TEXT NOT NULL, listing_id TEXT NOT NULL,
            observed_at TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(retailer, listing_id, observed_at, payload))""")
    def add(self, retailer, listing_id, observed_at, payload, *, commit=True):
        if not retailer.strip() or not listing_id.strip() or observed_at.utcoffset() is None:
            raise ValueError("Identity and timezone required")
        stamp = observed_at.astimezone(timezone.utc).isoformat(timespec="microseconds")
        self.db.execute("INSERT OR IGNORE INTO observations VALUES (?,?,?,?)",
            (retailer,listing_id,stamp,json.dumps(payload,sort_keys=True,allow_nan=False)))
        if commit:
            self.db.commit()
    def latest(self, retailer, listing_id):
        rows = self.db.execute("""SELECT observed_at,payload FROM observations
            WHERE retailer=? AND listing_id=? ORDER BY observed_at DESC""",
            (retailer,listing_id)).fetchall()
        if not rows:
            return None
        newest = [json.loads(p) for t,p in rows if t == rows[0][0]]
        return {"observed_at":rows[0][0],"observations":newest,
                "conflict":len(newest)>1}
