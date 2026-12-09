import unittest
from src.provider_evaluation import evaluate, WEIGHTS
from src.anchor_registry import candidates

class EvaluationTests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(evaluate(dict.fromkeys(WEIGHTS, 80))["score"], 80)
    def test_missing(self):
        result = evaluate({"product_accuracy": 100})
        self.assertIsNone(result["score"])
        self.assertEqual(result["coverage"], 25)
    def test_invalid(self):
        for value in (True, float("nan"), -1, 101):
            with self.assertRaises(ValueError):
                evaluate({"price_accuracy": value})
    def test_registry(self):
        row = next(candidates({"graded": [], "registry": [{"name": "com.example/search", "title": "Example"}]}))
        self.assertIsNone(row["score"])
        self.assertEqual(row["listing_type"], "registry")
        self.assertIsNone(row["smartprice_evaluation"]["score"])
