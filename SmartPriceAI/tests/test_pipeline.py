import unittest
from decimal import Decimal as D
from datetime import date
from providers.transport import discover
from providers.tinyfish import normalize
from providers.ecb import parse_rates
from src.normalization import normalize_currency
from src.comparison import compare
from src.export import sheet_rows

class PipelineTests(unittest.TestCase):
    def test_search_to_export(self):
        rows = [{"retailer":"A","product_id":"OEM1","price":"10",
                 "shipping":"2","fees":"0","in_stock":True,
                 "compatible":True,"direct_verified":True,
                 "vat_included":True,"condition":"new","currency":"EUR"},
                {"retailer":"B","product_id":"OEM1","price":"8",
                 "shipping":None,"fees":"0","in_stock":True,
                 "compatible":True,"direct_verified":True,
                 "vat_included":True,"condition":"new","currency":"EUR"}]
        found = discover(lambda query: rows,"Brand","OEM1","example.com")
        rates = parse_rates('<root><Cube time="2026-12-08"><Cube currency="SEK" rate="11"/></Cube></root>')
        # Synthetic observations represent a separate direct verification step.
        offers = [normalize_currency(normalize(row,"OEM1"),rates["EUR"],
                  date(2026,12,8),True) for row in found["candidates"]]
        result = compare(offers,"OEM1",{})
        self.assertEqual(len(result["by_price"]),1)
        self.assertEqual(result["by_price"][0]["total_sek"],D(132))
        self.assertEqual(result["by_value"],[])
        self.assertEqual(len(sheet_rows(rows)),3)
