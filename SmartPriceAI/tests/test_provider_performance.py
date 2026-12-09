import sqlite3
import unittest
from src.provider_performance import summarize, store, ranking
from src.provider_evaluation import WEIGHTS

class PerformanceTests(unittest.TestCase):
    def test_metrics(self):
        rows = [{"country":"SE","success":True,"verified_offer":True,"cost":"0.10","cost_kind":"actual","cost_currency":"EUR","latency_seconds":2},
                {"country":"DE","success":False,"cost":"0.10","cost_kind":"actual","cost_currency":"EUR","latency_seconds":4}]
        r = summarize(rows,countries=["SE","DE"],currency="EUR",cost_target="0.10",latency_target=2)
        self.assertEqual(r["evidence"],{"eu_coverage":50,"cost_efficiency":50,"latency":50})
        self.assertEqual(r["median_seconds"],3)
        self.assertEqual(r["cost_per_verified_offer"],"0.20")
    def test_unknown(self):
        r = summarize([{"country":"SE","cost":0,"cost_kind":"estimated","cost_currency":"EUR"}],countries=["SE","DE"],currency="EUR",cost_target=1,latency_target=1)
        self.assertEqual(r["evidence"],{})
        self.assertIsNone(r["actual_total_cost"])
    def test_history(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        store(db,"a","suite","policy",dict.fromkeys(WEIGHTS,80),{})
        store(db,"b","suite","policy",dict.fromkeys(WEIGHTS,90),{})
        store(db,"c","suite","policy",{}, {})
        store(db,"d","other","policy",dict.fromkeys(WEIGHTS,100),{})
        self.assertEqual([r["provider"] for r in ranking(db,"suite","policy")],["b","a","c"])
        store(db,"b","suite","policy",{}, {})
        self.assertEqual(ranking(db,"suite","policy")[0]["provider"],"a")
