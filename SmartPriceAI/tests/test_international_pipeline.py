import unittest
from unittest.mock import Mock
from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile
import csv,json
from src.currency import Rate
from src.international_pipeline import run_international

class InternationalPipelineTests(unittest.TestCase):
    def test_pipeline(self):
        day=date(2026,12,8)
        url="https://example.com/product"
        fish=Mock()
        fish.fetch.return_value={"results":[{"url":url,"text":"product"}]}
        charge={"amount":"10","currency":"EUR","vat_included":True}
        zero={**charge,"amount":"0"}
        row=dict(product_id="x",retailer="A",dispatch_country="DE",destination="SE",delivery_method="home",product=charge,shipping=charge,fees=zero,import_charges=zero,source=url,observed_on=day.isoformat(),deliverable=True,tax_verified=True,import_verified=True,in_stock=True,compatible=True)
        rates=lambda:{"EUR":Rate("EUR",Decimal(11),day,"fixture")}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"export.csv"
            result=run_international(fish,[url],"x","SE","home",[row],rates_loader=rates,as_of=day,export_path=path)
            self.assertEqual(result["ranking"][0][1],Decimal(220))
            with path.open(encoding="utf-8",newline="") as f:
                saved=list(csv.DictReader(f))[0]
            self.assertEqual(json.loads(saved["quote_json"])["shipping"]["currency"],"EUR")
            self.assertEqual(saved["destination"],"SE")
            fish.fetch.return_value={"results":[],"errors":[{"url":url}]}
            self.assertFalse(run_international(fish,[url],"x","SE","home",[row],rates_loader=rates,as_of=day)["ranking"])
