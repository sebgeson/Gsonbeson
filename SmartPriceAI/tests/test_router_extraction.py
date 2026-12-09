import unittest
from src.provider_router import route
from src.offer_extraction import extract

class RouterTests(unittest.TestCase):
    def test_fallback(self):
        ps=[dict(id=i,approved=True,available=True,currency="EUR",score=s,max_cost="0.1") for i,s in [("a",90),("b",80)]]
        r=route(ps,lambda p:{"verified":p=="b"},budget=".2",currency="EUR")
        self.assertEqual(r["provider"],"b")
        self.assertEqual(r["reserved_cost"],"0.2")
    def test_budget(self):
        p=dict(id="a",approved=True,available=True,currency="EUR",score=90,max_cost=1)
        self.assertIsNone(route([p],lambda p:self.fail("called"),budget=0,currency="EUR")["provider"])

class ExtractionTests(unittest.TestCase):
    def test_total(self):
        r=extract(dict(price="10",shipping="2",currency="EUR",vat_included=True,shipping_vat_included=True),source_url="https://example.org",observed="2026-12-09")
        self.assertEqual(r["total"],"12")
        self.assertFalse(r["verified"])
    def test_missing(self):
        r=extract(dict(price=10,currency="EUR"),source_url="https://example.org",observed="2026-12-09")
        self.assertIsNone(r["total"])
    def test_invalid(self):
        with self.assertRaises(ValueError):
            extract(dict(price="NaN",currency="EUR"),source_url="https://example.org",observed="2026-12-09")
