import unittest
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from providers.structured import structured
from src.pipeline import run_pipeline
from src.history import History
from src.sheets import HEADERS

class LiveRegressions(unittest.TestCase):
    def test_collection_timestamp(self):
        sheet=[list(HEADERS)]
        with closing(sqlite3.connect(":memory:")) as db, db:
            def collect():
                import time
                time.sleep(.01)
                return [dict(product_id="x",retailer="A",listing_id="1",
                    observed_at=datetime.now(timezone.utc).isoformat(),
                    price=10,currency="SEK",fees=None,shipping=None)]
            result=run_pipeline(collect,History(db),lambda:sheet,sheet.extend,"x")
            self.assertEqual(result["exported"],1)
            self.assertEqual(result["rejected"],[])
    def test_metadata_conflict(self):
        row={"url":"https://www.mekonomen.se/test","text":"224 kr\nPriser inkl. moms\n**Artikelnummer**: 15-0451103314\n**Tillverkare**: Bosch","page_metadata":{"other":{"product:price:amount":"299","product:price:currency":"SEK"}}}
        self.assertEqual(structured([row],"0451103314"),[])
        row["page_metadata"]["other"]["product:price:amount"]="224"
        self.assertEqual(len(structured([row],"0451103314")),1)
    def test_clean_html_without_scripts(self):
        self.assertEqual(structured([{"url":"https://rearon.se/test","format":"html","text":"<main>Product</main>"}],"x"),[])
