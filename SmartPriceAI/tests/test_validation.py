import unittest
from src.validation import exact_match, data_quality

class ValidationTests(unittest.TestCase):
    def test_format(self):
        self.assertTrue(exact_match("Bosch", "0451103314", "BOSCH", "0 451 103 314"))
    def test_wrong_article(self):
        self.assertFalse(exact_match("Bosch", "0451103314", "Bosch", "0451103312"))
    def test_wrong_brand(self):
        self.assertFalse(exact_match("Bosch", "123", "Other", "123"))
    def test_missing_shipping(self):
        self.assertIn("shipping", data_quality({"price": 59})["missing"])
    def test_zero_shipping(self):
        self.assertNotIn("shipping", data_quality({"shipping": 0})["missing"])
