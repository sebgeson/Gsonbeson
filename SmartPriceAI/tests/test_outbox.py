import sqlite3
import tempfile
import unittest
from pathlib import Path
from src.outbox import Outbox
from src.sheets import HEADERS
from src.history import History
from src.pipeline import run_pipeline
from datetime import datetime, timezone

class OutboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.db"
        self.db=sqlite3.connect(self.path)
        self.now=100
        self.q=Outbox(self.db,"sheet",lambda:self.now)
        self.sheet=[list(HEADERS)]
        self.row=[""]*len(HEADERS)
        self.row[2]="0451103314"
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def enqueue(self):
        with self.db:
            self.q.enqueue(self.row)
    def drain(self,append=None):
        return self.q.drain(lambda:self.sheet,append or self.sheet.extend)
    def test_restart(self):
        self.enqueue()
        self.db.close()
        self.db=sqlite3.connect(self.path)
        self.q=Outbox(self.db,"sheet",lambda:self.now)
        self.assertEqual(self.drain(),1)
        self.assertEqual(self.drain(),0)
    def test_duplicate(self):
        self.enqueue()
        self.enqueue()
        self.assertEqual(self.drain(),1)
    def test_lost_response(self):
        self.enqueue()
        def fail(rows):
            self.sheet.extend(rows)
            raise ConnectionError()
        with self.assertRaises(ConnectionError):
            self.drain(fail)
        self.assertEqual(self.drain(),0)
        self.now+=2
        self.assertEqual(self.drain(),0)
        self.assertEqual(len(self.sheet),2)
        self.assertEqual(self.db.execute("SELECT done FROM export_queue").fetchone()[0],1)
    def test_rollback(self):
        with self.assertRaises(RuntimeError):
            with self.db:
                self.q.enqueue(self.row)
                raise RuntimeError()
        self.assertEqual(self.drain(),0)
    def test_readback(self):
        self.enqueue()
        with self.assertRaises(RuntimeError):
            self.drain(lambda rows:None)
        self.assertEqual(self.db.execute("SELECT done FROM export_queue").fetchone()[0],0)
    def test_pipeline(self):
        history=History(self.db)
        stamp=datetime.now(timezone.utc)
        row=dict(product_id="x",retailer="A",listing_id="1",observed_at=stamp.isoformat(),price=10,currency="SEK")
        result=run_pipeline(lambda:[row],history,lambda:self.sheet,self.sheet.extend,"x",outbox=self.q)
        self.assertEqual(result["exported"],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM observations").fetchone()[0],1)
