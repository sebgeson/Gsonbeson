"""Wire authorized clients to the pipeline; extraction is explicitly injected."""
import os
from providers.http_clients import TinyFishClient, SheetsClient
from providers.oauth import RefreshTokenProvider
from src.pipeline import run_pipeline
from providers.structured import structured as default_extract

def run_live(history, urls, product_id, extract=default_extract, *, tinyfish=None, sheets=None, **options):
    tinyfish = tinyfish or TinyFishClient()
    sheets = sheets or SheetsClient(os.getenv("SMARTPRICE_SPREADSHEET_ID"),
                                   RefreshTokenProvider.from_env())
    def collect():
        response = tinyfish.fetch(urls)
        if not isinstance(response,dict) or not isinstance(response.get("results"),list):
            raise ValueError("Unexpected TinyFish response")
        if response.get("errors"):
            raise RuntimeError("Incomplete TinyFish collection")
        return extract(response["results"],product_id)
    return run_pipeline(collect,history,sheets.read_rows,sheets.append_raw,product_id,**options)

def run_hybrid_live(history, urls, product_id, *, tinyfish=None, sheets=None,
                    allowed_hosts=(), **options):
    from providers.hybrid import collect_hybrid
    tinyfish = tinyfish or TinyFishClient()
    sheets = sheets or SheetsClient(os.getenv("SMARTPRICE_SPREADSHEET_ID"),
                                   RefreshTokenProvider.from_env())
    issues=[]
    def collect():
        result=collect_hybrid(tinyfish,urls,product_id,allowed_hosts=allowed_hosts)
        issues.extend(result["issues"])
        return result["rows"]
    result=run_pipeline(collect,history,sheets.read_rows,sheets.append_raw,product_id,**options)
    return {**result,"collection_issues":issues}
