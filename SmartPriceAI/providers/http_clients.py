"""Standalone HTTPS clients. No credentials in source or logs."""
import json
import os
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode, quote
from urllib.error import HTTPError, URLError

class APIError(RuntimeError):
    def __init__(self, status=None):
        self.status = status
        super().__init__(f"API request failed ({status or 'transport'})")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def request_json(method, url, headers, body=None, timeout=30):
    req = Request(url, data=None if body is None else json.dumps(body).encode(),
                  headers={**headers, "Content-Type":"application/json"}, method=method)
    try:
        with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            data = response.read(10_000_001)
            if len(data)>10_000_000:
                raise APIError()
            return json.loads(data)
    except HTTPError as exc:
        with exc:
            status = exc.code
        raise APIError(status) from None
    except (URLError, TimeoutError, ValueError, OSError):
        raise APIError() from None

class TinyFishClient:
    def __init__(self, api_key=None, transport=request_json):
        self.key = api_key or os.environ.get("TINYFISH_API_KEY")
        if not self.key:
            raise ValueError("TINYFISH_API_KEY required")
        self.transport = transport
    def search(self, query):
        return self.transport("GET","https://api.search.tinyfish.ai?"+urlencode({"query":query}),
                              {"X-API-Key":self.key})
    def fetch(self, urls):
        urls=list(urls)
        if not 1<=len(urls)<=10 or any(not u.startswith("https://") for u in urls):
            raise ValueError("Expected 1–10 HTTPS URLs")
        return self.transport("POST","https://api.fetch.tinyfish.ai",
                              {"X-API-Key":self.key},{"urls":urls,"ttl":0})

class SheetsClient:
    sheet_name = "Observations"
    last_column = "L"

    def __init__(self, spreadsheet_id, token_provider, transport=request_json):
        if not spreadsheet_id:
            raise ValueError("Spreadsheet ID required")
        self.base="https://sheets.googleapis.com/v4/spreadsheets/"+quote(spreadsheet_id,safe="")+"/values/"
        self.token_provider=token_provider
        self.transport=transport
    def call(self, method, suffix, body=None):
        token=self.token_provider()
        if not token:
            raise ValueError("OAuth token required")
        return self.transport(method,self.base+suffix,{"Authorization":"Bearer "+token},body)
    def _encoded_range(self, row=""):
        return quote(f"{self.sheet_name}!A{row}:{self.last_column}{row}", safe="")

    def _read_values(self, row=""):
        suffix = self._encoded_range(row) + "?valueRenderOption=UNFORMATTED_VALUE"
        return self.call("GET", suffix).get("values", [])

    def read_header(self):
        rows = self._read_values(row="1")
        return rows[0] if rows else []

    def read_rows(self):
        return self._read_values()

    def append_raw(self, rows):
        suffix = self._encoded_range() + ":append?valueInputOption=RAW&insertDataOption=INSERT_ROWS"
        return self.call("POST", suffix, {"values": rows})


class InternationalSheetsClient(SheetsClient):
    sheet_name = "'International Observations'"
    last_column = "V"
