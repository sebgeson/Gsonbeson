import sqlite3
import unittest
from src.provider_performance import store
from src.provider_sync import HEADERS, sync

class FakeSheet:
    def __init__(self):
        self.rows=[HEADERS[:]]
        self.fail=False
    def read_history(self):
        return [r[:] for r in self.rows]
    def write_history(self,first,rows):
        assert first==24+len(self.rows)
        self.rows.extend(rows)
        if self.fail:
            raise RuntimeError("Lost response")

class SyncTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.sheet=FakeSheet()
        store(self.db,"TinyFish","product-v2","v1",{},{"currency":"EUR","calls":1})
    def test_repeat(self):
        self.assertEqual(sync(self.db,self.sheet,"test"),{"exported":1,"skipped":0})
        self.assertEqual(sync(self.db,self.sheet,"test"),{"exported":0,"skipped":1})
        self.assertEqual(self.sheet.rows[1][5],"")
        self.assertEqual(self.sheet.rows[1][11],1)
    def test_lost_response(self):
        self.sheet.fail=True
        with self.assertRaises(RuntimeError):
            sync(self.db,self.sheet,"test")
        self.assertEqual(sync(self.db,self.sheet,"test")["skipped"],1)
        self.assertEqual(len(self.sheet.rows),2)
        self.assertEqual(self.db.execute("SELECT status FROM provider_sync_log ORDER BY rowid").fetchall(),[("failed",),("success",)])
    def test_header(self):
        self.sheet.rows=[["wrong"]]
        with self.assertRaises(ValueError):
            sync(self.db,self.sheet,"test")
    def test_conflict(self):
        sync(self.db,self.sheet,"test")
        self.sheet.rows[1][1]="changed"
        with self.assertRaises(ValueError):
            sync(self.db,self.sheet,"test")
