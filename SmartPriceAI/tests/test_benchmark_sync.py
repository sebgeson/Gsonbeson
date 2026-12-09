import sqlite3
import unittest
from src.provider_benchmark import run_and_store
from src.provider_sync import HEADERS, sync

class Sheet:
    def __init__(self):
        self.rows=[HEADERS[:]]
        self.fail=False
    def read_history(self):
        return [r[:] for r in self.rows]
    def write_history(self, first, rows):
        if self.fail:
            raise OSError("offline")
        self.rows.extend(rows)

class BenchmarkSyncTests(unittest.TestCase):
    def test_completion_and_retry(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        sheet=Sheet()
        case={"id":"a","country":"SE","product_id":"A","price":10,"shipping":2,"currency":"EUR"}
        sheet.fail=True
        result=run_and_store([case],lambda c:dict(c),db=db,provider="test",suite_id="test",policy_id="test",countries=["SE"],currency="EUR",cost_target=1,latency_target=2,sync_client=sheet,destination="test")
        self.assertEqual(result["sync"]["status"],"failed")
        self.assertEqual(db.execute("SELECT run_id FROM provider_runs").fetchone()[0],result["run_id"])
        sheet.fail=False
        self.assertEqual(sync(db,sheet,"test")["exported"],1)
        self.assertEqual(sync(db,sheet,"test")["skipped"],1)
        self.assertEqual(sheet.rows[1][13],result["run_id"])
        self.assertEqual(sheet.rows[1][5],"")
