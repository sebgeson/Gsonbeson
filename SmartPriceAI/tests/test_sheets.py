import unittest
from src.sheets import HEADERS, export_observations

class SheetsTests(unittest.TestCase):
    def test_export(self):
        writes = []
        count = export_observations([{"product_id":"0451103314","price":77,"delivery_method":"home"}],lambda:HEADERS,writes.extend)
        self.assertEqual(count,1)
        self.assertEqual(writes[0][2],"0451103314")
        self.assertEqual(writes[0][6],"")
        self.assertEqual(writes[0][-1],"home")
    def test_schema_mismatch(self):
        writes = []
        with self.assertRaises(ValueError):
            export_observations([{}],lambda:["wrong"],writes.extend)
        self.assertEqual(writes,[])
    def test_empty(self):
        writes = []
        self.assertEqual(export_observations([],lambda:HEADERS,writes.extend),0)
        self.assertEqual(writes,[])
    def test_transport_failure(self):
        def fail(rows):
            raise ConnectionError("offline")
        with self.assertRaises(ConnectionError):
            export_observations([{}],lambda:HEADERS,fail)
