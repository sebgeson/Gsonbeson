import unittest
from src.product_matching import gtin, match

class ProductMatchingTests(unittest.TestCase):
    def test_gtin(self):
        self.assertEqual(gtin("4006381333931"),"04006381333931")
        self.assertIsNone(gtin("4006381333932"))
    def test_mpn_brand(self):
        self.assertTrue(match({"mpn":"A-1","brand":"Bosch"},{"mpn":"a-1","brand":"BOSCH"})["matched"])
        self.assertFalse(match({"mpn":"A-1"},{"mpn":"A-1"})["matched"])
    def test_conflict(self):
        self.assertFalse(match({"gtin":"4006381333931","pack_size":2},{"gtin":"4006381333931","pack_size":1})["matched"])
    def test_condition(self):
        self.assertFalse(match({"gtin":"4006381333931","condition":"new"},{"gtin":"4006381333931","condition":"used"})["matched"])
    def test_sku(self):
        self.assertFalse(match({"sku":"123"},{"sku":"123"})["matched"])
