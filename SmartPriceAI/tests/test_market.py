import unittest
from decimal import Decimal as D
from src.engine import Offer
from src.delivery import Delivery
from src.offer_identity import OfferIdentity
from src.market import Listing, compare_market
from src.scoring import WEIGHTS

class MarketTests(unittest.TestCase):
    def listing(self, key, price):
        return Listing(OfferIdentity("A",key,"p"),
            Offer("p","A",D(price),None,None,True,True,True),
            (Delivery("home",D(10),D(0),True),))
    def test_individual_scores(self):
        a,b = self.listing("1",100),self.listing("2",110)
        result = compare_market([a,b],"p","home",{b.identity:dict.fromkeys(WEIGHTS,100)})
        self.assertEqual(result["by_price"][0]["identity"],a.identity)
        self.assertEqual(result["by_value"][0]["identity"],b.identity)
    def test_duplicate(self):
        a = self.listing("1",100)
        with self.assertRaises(ValueError):
            compare_market([a,a],"p","home",{})
    def test_method(self):
        self.assertEqual(compare_market([self.listing("1",100)],"p","store_pickup",{})["by_price"],[])
