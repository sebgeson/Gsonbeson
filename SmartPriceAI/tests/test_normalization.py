import unittest
from datetime import date
from decimal import Decimal as D
from dataclasses import replace
from src.engine import Offer
from src.currency import Rate
from src.normalization import normalize_currency
from src.offer_identity import OfferIdentity

class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026,12,8)
        self.rate = Rate("EUR", D(11), self.day, "synthetic fixture")
        self.offer = Offer("a","A",D(100),D(10),D(0),True,True,True,currency="EUR")
    def test_total(self):
        self.assertEqual(normalize_currency(self.offer,self.rate,self.day,True).total(),D(1210))
    def test_unknown_shipping(self):
        self.assertIsNone(normalize_currency(replace(self.offer,shipping=None),self.rate,self.day,True).total())
    def test_stale(self):
        with self.assertRaises(ValueError):
            normalize_currency(self.offer,self.rate,date(2026,12,20),True)
    def test_future(self):
        with self.assertRaises(ValueError):
            normalize_currency(self.offer,self.rate,date(2026,12,7),True)
    def test_wrong_currency(self):
        with self.assertRaises(ValueError):
            normalize_currency(replace(self.offer,currency="USD"),self.rate,self.day,True)
    def test_identity(self):
        self.assertNotEqual(OfferIdentity("A","1","a"),OfferIdentity("A","2","a"))
    def test_empty_identity(self):
        with self.assertRaises(ValueError):
            OfferIdentity("A","","a")
