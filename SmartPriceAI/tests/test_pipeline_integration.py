import sqlite3
import unittest
from datetime import datetime, timezone
from src.history import History
from src.pipeline import run_pipeline
from src.sheets import HEADERS

class PipelineIntegration(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.history = History(self.db)
        self.sheet = [list(HEADERS)]
        self.now = datetime(2026,12,8,12,tzinfo=timezone.utc)
        self.row = dict(product_id="0451103314", retailer="A", listing_id="1",
            observed_at=self.now.isoformat(), price=77, shipping=89, fees=0,
            currency="SEK", in_stock=True, compatible=True, direct_verified=True,
            vat_included=True, condition="new", delivery_method="pickup_point")
    def tearDown(self):
        self.db.close()
    def run_rows(self, rows, append=None):
        return run_pipeline(lambda:rows,self.history,lambda:self.sheet,
            append or self.sheet.extend,"0451103314",now=self.now,
            delivery_method="pickup_point")
    def test_roundtrip(self):
        result=self.run_rows([self.row])
        self.assertEqual(result["exported"],1)
        self.assertEqual(result["ranking"][0][1],166)
        self.assertEqual(self.run_rows([self.row])["exported"],0)
    def test_ambiguous_write(self):
        def fail(rows):
            self.sheet.extend(rows)
            raise ConnectionError("response lost")
        with self.assertRaises(ConnectionError):
            self.run_rows([self.row],fail)
        self.assertEqual(self.run_rows([self.row])["exported"],0)
        self.assertEqual(len(self.sheet),2)
    def test_missing_fee(self):
        self.assertEqual(self.run_rows([dict(self.row,fees=None)])["ranking"],[])
    def test_delivery_separation(self):
        result=self.run_rows([self.row,dict(self.row,delivery_method="home",shipping=169)])
        self.assertEqual(result["exported"],2)
        self.assertEqual(len(result["ranking"]),1)
    def test_stale(self):
        result=self.run_rows([dict(self.row,observed_at="2026-12-01T12:00:00+00:00")])
        self.assertEqual(result["exported"],0)
        self.assertEqual(len(result["rejected"]),1)
    def test_readback_failure(self):
        with self.assertRaises(RuntimeError):
            self.run_rows([self.row],lambda rows:None)
    def test_numeric_roundtrip(self):
        self.run_rows([self.row])
        self.sheet[1][3]="77.00"
        self.assertEqual(self.run_rows([self.row])["exported"],0)
