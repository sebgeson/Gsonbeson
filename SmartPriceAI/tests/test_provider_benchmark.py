import unittest
from src.provider_benchmark import run

class BenchmarkTests(unittest.TestCase):
    def test_exact(self):
        case = {"id":"a","product_id":"OEM1","price":"10.00","shipping":"2","currency":"SEK"}
        result = run([case], lambda c: dict(c), clock=iter([0, 1]).__next__)
        self.assertEqual(result["evidence"]["price_accuracy"],100)
        self.assertEqual(result["mean_latency_seconds"],1)
        self.assertIsNone(result["evaluation"]["score"])
    def test_failure(self):
        def fetch(c):
            raise OSError("offline")
        result = run([{"id":"a","product_id":"OEM1"}],fetch)
        self.assertEqual(result["evidence"]["reliability"],0)
        self.assertEqual(result["evidence"]["product_accuracy"],0)
        self.assertNotIn("shipping_accuracy",result["evidence"])
    def test_currency(self):
        result = run([{"id":"a","price":10,"currency":"SEK"}],lambda c: {"price":10,"currency":"EUR"})
        self.assertEqual(result["evidence"]["price_accuracy"],0)
    def test_budget(self):
        with self.assertRaises(ValueError):
            run([{"id":"a"},{"id":"b"}],lambda c: self.fail("called"),max_calls=1)
