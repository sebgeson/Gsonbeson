import unittest
import sqlite3
from datetime import datetime, timezone, timedelta
from src.history import History

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.h = History(self.db)
        self.t = datetime(2026,12,8,tzinfo=timezone.utc)
    def test_latest_not_cheapest(self):
        self.h.add("A","1",self.t,{"price":100})
        self.h.add("A","1",self.t+timedelta(hours=1),{"price":120})
        self.assertEqual(self.h.latest("A","1")["observations"],[{"price":120}])
    def test_duplicate(self):
        for _ in range(2):
            self.h.add("A","1",self.t,{"price":100})
        self.assertFalse(self.h.latest("A","1")["conflict"])
    def test_conflict(self):
        for p in (100,120):
            self.h.add("A","1",self.t,{"price":p})
        self.assertTrue(self.h.latest("A","1")["conflict"])
    def test_unknown_newer(self):
        self.h.add("A","1",self.t,{"price":100})
        self.h.add("A","1",self.t+timedelta(hours=1),{"price":None})
        self.assertIsNone(self.h.latest("A","1")["observations"][0]["price"])
