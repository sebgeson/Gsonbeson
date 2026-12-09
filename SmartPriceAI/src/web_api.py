"""Read-only WSGI API with explicitly injected offer storage."""
import json
from urllib.parse import parse_qs
from src.web_results import results

def create_app(load_offers):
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
                try:
                    rows=results(load_offers(),currency=currency,query=query)
                except Exception as exc:
                    raise RuntimeError("offer storage unavailable") from exc
                fields=("product_id","total","currency","price","shipping","stock","source_url","observed")
                body={"offers":[{k:r.get(k) for k in fields} for r in rows]}
        except ValueError:
            status,body="400 Bad Request",{"error":"invalid_query"}
        except Exception:
            status,body="500 Internal Server Error",{"error":"unavailable"}
        try:
            data=json.dumps(body,ensure_ascii=False,allow_nan=False).encode("utf-8")
        except (TypeError,ValueError,UnicodeError):
            status="500 Internal Server Error"
            data=b\'{"error":"unavailable"}\'
        start_response(status,[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(data))),("Cache-Control","no-store"),("X-Content-Type-Options","nosniff")])
        return [data]
    return app
