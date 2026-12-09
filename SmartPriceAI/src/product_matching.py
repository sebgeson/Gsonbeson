"""Conservative, typed product identity matching."""
import re
import unicodedata

def gtin(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{8}|[0-9]{12}|[0-9]{13}|[0-9]{14}", value):
        return None
    if sum(int(c)*(3 if i%2 else 1) for i,c in enumerate(reversed(value)))%10:
        return None
    return value.zfill(14)

def norm(value):
    return unicodedata.normalize("NFKC", value).strip().casefold() if isinstance(value,str) else ""

def match(expected, candidate):
    reasons=[]
    evidence=[]
    for field in ("gtin","mpn","brand","pack_size","condition"):
        a,b=expected.get(field),candidate.get(field)
        if a is None:
            continue
        if b is None:
            reasons.append("missing:"+field)
            continue
        if field=="gtin":
            equal=gtin(a) is not None and gtin(a)==gtin(b)
        elif field=="pack_size":
            equal=type(a) is int and type(b) is int and a>0 and a==b
        else:
            equal=bool(norm(a)) and norm(a)==norm(b)
        (evidence if equal else reasons).append(field if equal else "conflict:"+field)
    strong="gtin" in evidence or {"mpn","brand"}<=set(evidence)
    if not strong:
        reasons.append("no_strong_identity")
    return {"matched":not reasons,"score":100 if not reasons else 0,"evidence":evidence,"reasons":reasons}
