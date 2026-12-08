import unittest
from decimal import Decimal as D
from datetime import date
from src.currency import Rate, gross_sek
from src.scoring import weighted_score, WEIGHTS

class CurrencyScoringTests(unittest.TestCase):
    def setUp(self):
        self.rate = Rate("EUR", D("11"), date(2026,12,8), "synthetic fixture")
    def test_gross(self):
        self.assertEqual(gross_sek(D("100"),self.rate,True),D("1100"))
    def test_net(self):
        self.assertEqual(gross_sek(D("100"),self.rate,False,D(".25")),D("1375"))
    def test_unknown_vat(self):
        with self.assertRaises(ValueError):
            gross_sek(D("100"),self.rate,None)
    def test_missing_score(self):
        self.assertIsNone(weighted_score({"price":100}))
    def test_full_score(self):
        self.assertEqual(weighted_score(dict.fromkeys(WEIGHTS,100)),D("100"))
    def test_irrelevant(self):
        self.assertEqual(weighted_score(dict.fromkeys(WEIGHTS,80),("delivery",)),D("80"))
