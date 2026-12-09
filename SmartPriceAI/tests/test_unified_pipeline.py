import sqlite3
import unittest
from src.unified_pipeline import execute
from src.provider_sync import HEADERS, sync

class Sheet:
    def __init__(self):
        self.rows=[HEADERS[:]]
    def read_history(self):
        return [r[:] for r in self.rows]
    def write_history(self,first,rows):
        self.rows.extend(rows)

class PipelineTests(unittest.TestCase):
    def test_end_to_end(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        sheet=Sheet()
        providers=[dict(id=i,approved=True,available=True,currency="EUR",score=s,max_cost=".1") for i,s in [("a",90),("b",80)]]
        case=dict(id="1",country="SE",product_id="X",price=10,shipping=2,currency="EUR")
        def fetch(pid,c):
            return dict(data=dict(product_id="X" if pid=="b" else "Y",price=10,shipping=2,currency="EUR",vat_included=True,shipping_vat_included=True),source_url="https://example.org",observed="2026-12-09")
        result=execute([case],providers,fetch,lambda c,o:c["product_id"]==o["product_id"],db=db,suite_id="test",policy_id="test",countries=["SE"],currency="EUR",budget=".2",cost_target=1,latency_target=2,sync_client=sheet,destination="test")
        self.assertEqual(result["decisions"][0]["provider"],"b")
        self.assertEqual(result["reserved_cost"],"0.2")
        self.assertEqual(result["sync"]["exported"],1)
        self.assertEqual(sheet.rows[1][13],result["run_id"])
        self.assertEqual(sync(db,sheet,"test")["skipped"],1)
        self.assertIsNone(result["evaluation"]["score"])

    def test_strict_identity_rejects_wrong_brand(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        providers=[dict(id=i,approved=True,available=True,currency="EUR",score=s,max_cost=".1") for i,s in [("a",90),("b",80)]]
        case=dict(id="1",country="SE",product_id="X",mpn="X",brand="Bosch",price=10,shipping=2,currency="EUR")
        def fetch(pid,c):
            return dict(data=dict(product_id="X",mpn="X",brand="Bosch" if pid=="b" else "Other",price=10,shipping=2,currency="EUR",vat_included=True,shipping_vat_included=True),source_url="https://example.org",observed="2026-12-09")
        result=execute([case],providers,fetch,lambda c,o:True,db=db,suite_id="strict",policy_id="test",countries=["SE"],currency="EUR",budget=".2",cost_target=1,latency_target=2,strict_identity=True)
        self.assertEqual(result["decisions"][0]["provider"],"b")
