"""Read-only WSGI API with explicitly injected offer storage."""
import json
import re
from decimal import Decimal
from urllib.parse import parse_qs
from src.web_results import _scope, preliminary_results, results

def create_app(load_offers, *, load_checkout_report=None):
    def app(environ,start_response):
        status="200 OK"
        try:
            if environ.get("PATH_INFO")!="/api/offers":
                status,body="404 Not Found",{"error":"not_found"}
            elif environ.get("REQUEST_METHOD")!="GET":
                status,body="405 Method Not Allowed",{"error":"method_not_allowed"}
            else:
                params=parse_qs(environ.get("QUERY_STRING",""),max_num_fields=10)
                currency=params.get("currency",["SEK"])[0]
                query=params.get("q",[""])[0]
                if len(currency)!=3 or not currency.isascii() or not currency.isalpha() or currency!=currency.upper() or len(query)>200:
                    raise ValueError("invalid query")
                if any(len(v)!=1 for v in params.values()):
                    raise ValueError("duplicate query parameter")
                scope_fields = ("quantity", "postcode", "delivery_method")
                scope = None
                if any(k in params for k in scope_fields):
                    quantity, postcode, method = (
                        params.get(k, [""])[0].strip().casefold() for k in scope_fields
                    )
                    postcode = postcode.replace(" ", "")
                    if not re.fullmatch(r"[1-9][0-9]{0,3}", quantity) or not re.fullmatch(r"[0-9]{5}", postcode) or not 1 <= len(method) <= 80:
                        raise ValueError("invalid delivery scope")
                    scope = (quantity, postcode, method)
                try:
                    checkout = load_checkout_report() if load_checkout_report is not None else None
                    offers=list(load_offers() if checkout is None else checkout["offers"])
                    rows=results(offers,currency=currency,query=query,scope=scope)
                    preliminary=preliminary_results(offers,currency=currency,query=query,scope=scope)
                except Exception as exc:
                    raise RuntimeError("offer storage unavailable") from exc
                fields=("product_id","total","currency","price","shipping","stock","source_url","observed","quantity","postcode","delivery_method")
                body={"offers":[{**{k:r.get(k) for k in fields},
                                 **({k:r[k] for k in ("goods_subtotal", "fees") if k in r}
                                    if checkout is not None else {}),
                                 **({"evidence_origin": r["evidence_origin"]}
                                    if checkout is not None and r.get("evidence_origin") in
                                    ("browser_checkout", "reviewed_checkout_image") else {})} for r in rows],
                      "preliminary":[{**{k:r.get(k) for k in fields},
                                      **({"preliminary_reason": r["preliminary_reason"]}
                                         if r.get("preliminary_reason") == "pack_quantity_unconfirmed_or_mismatch"
                                         else {})} for r in preliminary]}
                if checkout is not None:
                    case = checkout["case"]
                    applicable = (case["currency"] == currency
                                  and query.casefold() in case["product_id"].casefold()
                                  and (scope is None or _scope(case) == scope))
                    body["checkout_status"] = checkout["status"] if applicable else "no_matching_checkout"
                    body["checkout_outcomes"] = checkout["outcomes"] if applicable else []
                    if applicable and checkout["status"] == "compared" and len(rows) >= 2:
                        difference = Decimal(rows[1]["total"]) - Decimal(rows[0]["total"])
                        if difference > 0:
                            body["checkout_price_gap"] = format(difference, "f")

        except ValueError:
            status,body="400 Bad Request",{"error":"invalid_query"}
        except Exception:
            status,body="500 Internal Server Error",{"error":"unavailable"}
        try:
            data=json.dumps(body,ensure_ascii=False,allow_nan=False).encode("utf-8")
        except (TypeError,ValueError,UnicodeError):
            status="500 Internal Server Error"
            data=b'{"error":"unavailable"}'
        start_response(status,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
        return [data]
    return app
