import sqlite3
import unittest
from src.anchor_registry import discover, report, candidates

class RegistryTests(unittest.TestCase):
    def test_discovery_history(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        payload = {"graded": [{"slug": "a", "score": 80, "priceSummary": "free"}],
                   "indexed": [{"slug": "b"}]}
        fetch = lambda q: payload
        first = discover(db, ("one", "two"), fetch)
        self.assertEqual(len(first["changes"]), 2)
        self.assertEqual(discover(db, ("one",), fetch)["changes"], [])
        payload["graded"][0]["score"] = 90
        self.assertEqual(discover(db, ("one",), fetch)["changes"], [{"slug": "a", "change": "updated"}])
        self.assertEqual(report(db)["candidates"][0]["score"], 90)
        self.assertIsNone(report(db)["candidates"][1]["score"])
    def test_invalid_schema(self):
        with self.assertRaises(ValueError):
            list(candidates({}))
    def test_unknown_coverage(self):
        row = next(candidates({"graded": [{"slug": "a", "score": 80}]}))
        self.assertEqual(row["eu_coverage"], "unverified")
        self.assertEqual(row["status"], "candidate")

if __name__ == "__main__":
    unittest.main()
