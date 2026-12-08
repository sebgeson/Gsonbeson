from datetime import datetime, timedelta
from src.market import compare_market

def compare_current(history, identities, decode, product_id, method, assessments, now, max_age=timedelta(days=1)):
    if now.utcoffset() is None or max_age < timedelta(0):
        raise ValueError("Invalid freshness policy")
    listings, excluded = [], []
    for identity in dict.fromkeys(identities):
        row = history.latest(identity.retailer, identity.listing_id)
        reason = None
        if row is None:
            reason = "missing"
        elif row["conflict"]:
            reason = "conflict"
        elif not timedelta(0) <= now-datetime.fromisoformat(row["observed_at"]) <= max_age:
            reason = "stale_or_future"
        else:
            listing = decode(row["observations"][0])
            if listing.identity != identity:
                reason = "identity_mismatch"
            else:
                listings.append(listing)
        if reason:
            excluded.append((identity,reason))
    return {**compare_market(listings,product_id,method,assessments),"excluded":excluded}
