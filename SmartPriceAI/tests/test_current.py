import unittest
import sqlite3
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from src.history import History
from src.current import compare_current
from src.market import Listing
from src.offer_identity import OfferIdentity
from src.engine import Offer
from src.delivery import Delivery

class CurrentTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        self.h = History(db)
        self.now = datetime(2026,12,8,tzinfo=timezone.utc)
        self.i = OfferIdentity("A","1","p")
    def decode(self,row):
        return Listing(self.i,Offer("p","A",D(row["price"]),None,None,True,True,True),
                       (Delivery("home",D(10),D(0),True),))
    def compare(self):
        return compare_current(self.h,[self.i],self.decode,"p","home",{},self.now)
    def test_latest(self):
        self.h.add("A","1",self.now-timedelta(hours=1),{"price":80})
        self.h.add("A","1",self.now,{"price":100})
        self.assertEqual(self.compare()["by_price"][0]["total_sek"],D(110))
    def test_stale(self):
        self.h.add("A","1",self.now-timedelta(days=2),{"price":80})
        self.assertEqual(self.compare()["excluded"][0][1],"stale_or_future")
    def test_conflict(self):
        for p in (80,100):
            self.h.add("A","1",self.now,{"price":p})
        self.assertEqual(self.compare()["excluded"][0][1],"conflict")
    def test_future(self):
        self.h.add("A","1",self.now+timedelta(hours=1),{"price":80})
        self.assertEqual(self.compare()["excluded"][0][1],"stale_or_future")
    def test_missing(self):
        self.assertEqual(self.compare()["excluded"][0][1],"missing")
