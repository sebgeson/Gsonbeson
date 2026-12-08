import unittest
from decimal import Decimal as D
from dataclasses import replace
from src.engine import Offer, rank

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.offer = Offer("OEM1", "A", D("100"), D("20"), D("0"), True, True, True)

    def test_total(self):
        self.assertEqual(self.offer.total(), D("120"))

    def test_missing_shipping(self):
        self.assertIsNone(replace(self.offer, shipping=None).total())

    def test_incompatible(self):
        self.assertIsNone(replace(self.offer, compatible=False).total())

    def test_stock(self):
        self.assertIsNone(replace(self.offer, in_stock=False).total())

    def test_unverified(self):
        self.assertIsNone(replace(self.offer, verified=False).total())

    def test_currency(self):
        self.assertIsNone(replace(self.offer, currency="EUR").total())

    def test_ranking(self):
        other = replace(self.offer, retailer="B", price=D("180"))
        result = rank([other, self.offer], "OEM1")
        self.assertEqual(result[0][2], D("100"))
        self.assertEqual(result[1][2], D("60"))

    def test_used_separate(self):
        self.assertEqual(rank([replace(self.offer, condition="used")], "OEM1"), [])

    def test_zero(self):
        self.assertIsNone(replace(self.offer, price=D("0"), shipping=D("0")).total())

if __name__ == "__main__":
    unittest.main()
