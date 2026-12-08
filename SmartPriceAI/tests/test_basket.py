import unittest
from decimal import Decimal as D
from src.engine import Offer
from src.basket import cheapest_basket

def offer(pid, store, price):
    return Offer(pid, store, D(price), None, D(0), True, True, True)

class BasketTests(unittest.TestCase):
    def test_combined_shipping(self):
        options = {"a":[offer("a","A",10),offer("a","B",15)],
                   "b":[offer("b","B",10)]}
        result = cheapest_basket(options, lambda store, items: D(10))
        self.assertEqual(result[0], D(35))
    def test_unknown_shipping(self):
        self.assertIsNone(cheapest_basket({"a":[offer("a","A",10)]}, lambda s,i: None))
    def test_missing_product(self):
        self.assertIsNone(cheapest_basket({"a":[]}, lambda s,i: D(0)))
