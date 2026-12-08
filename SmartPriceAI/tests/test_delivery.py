import unittest
from decimal import Decimal as D
from src.engine import Offer
from src.delivery import Delivery, delivery_totals, rank_delivery

class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.offer = Offer("a","A",D(77),None,None,True,True,True)
    def test_separate_methods(self):
        options = [Delivery("pickup_point",D(89),D(0),True),
                   Delivery("home",D(169),D(0),True)]
        self.assertEqual(delivery_totals(self.offer,options),
                         [("pickup_point",D(166)),("home",D(246))])
        self.assertEqual(rank_delivery([(self.offer,options)],"a","home"),[("A",D(246))])
    def test_unknown_fee(self):
        self.assertEqual(delivery_totals(self.offer,[Delivery("home",D(169),None,True)]),[("home",None)])
    def test_unverified(self):
        self.assertEqual(rank_delivery([(self.offer,[Delivery("home",D(0),D(0),False)])],"a","home"),[])
    def test_no_matching_method(self):
        self.assertEqual(rank_delivery([(self.offer,[Delivery("store_pickup",D(0),D(0),True)])],"a","home"),[])
