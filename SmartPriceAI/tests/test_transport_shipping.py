import unittest
from decimal import Decimal as D
from providers.transport import discover
from providers.shipping import shipping_quote

class TransportShippingTests(unittest.TestCase):
    def test_fallback(self):
        calls = []
        def search(q):
            calls.append(q)
            if len(calls)==1:
                raise TimeoutError()
            return [{"title":"candidate"}]
        result = discover(search,"Bosch","123","example.com")
        self.assertEqual(len(calls),2)
        self.assertFalse(result["verified"])
    def test_unknown(self):
        self.assertIsNone(shipping_quote(D(100),None))
    def test_threshold(self):
        self.assertEqual(shipping_quote(D(700),D(49),D(699)),D(0))
    def test_below_threshold(self):
        self.assertEqual(shipping_quote(D(100),D(49),D(699)),D(49))
