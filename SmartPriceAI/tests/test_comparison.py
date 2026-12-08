import unittest
from decimal import Decimal as D
from src.engine import Offer
from src.comparison import compare
from src.scoring import WEIGHTS

class ComparisonTests(unittest.TestCase):
    def test_missing_assessment(self):
        o = Offer("a","A",D(100),D(0),D(0),True,True,True)
        result = compare([o],"a",{})
        self.assertEqual(len(result["by_price"]),1)
        self.assertEqual(result["by_value"],[])
    def test_verified_value(self):
        o = Offer("a","A",D(100),D(0),D(0),True,True,True)
        result = compare([o],"a",{"A":dict.fromkeys(WEIGHTS,100)})
        self.assertEqual(result["by_value"][0]["weighted_score"],D(100))
