import unittest
from providers.http_clients import TinyFishClient, SheetsClient, APIError

class ClientTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
    def transport(self,*args):
        self.calls.append(args)
        return {"values":[["header"]]}
    def test_search(self):
        TinyFishClient("test",self.transport).search("a & b")
        self.assertIn("query=a+%26+b",self.calls[0][1])
        self.assertEqual(self.calls[0][2]["X-API-Key"],"test")
    def test_fetch(self):
        TinyFishClient("test",self.transport).fetch(["https://example.com"])
        self.assertEqual(self.calls[0][3]["ttl"],0)
    def test_invalid_fetch(self):
        with self.assertRaises(ValueError):
            TinyFishClient("test",self.transport).fetch(["http://example.com"])
        self.assertFalse(self.calls)
    def test_sheets_read(self):
        self.assertEqual(SheetsClient("id",lambda:"token",self.transport).read_rows(),[["header"]])
        self.assertEqual(self.calls[0][2]["Authorization"],"Bearer token")
    def test_sheets_append(self):
        SheetsClient("id",lambda:"token",self.transport).append_raw([["0451103314"]])
        self.assertIn("valueInputOption=RAW",self.calls[0][1])
        self.assertEqual(self.calls[0][3]["values"],[["0451103314"]])
    def test_missing_token(self):
        with self.assertRaises(ValueError):
            SheetsClient("id",lambda:None,self.transport).read_rows()
        self.assertFalse(self.calls)
    def test_no_blind_retry(self):
        def fail(*args):
            self.calls.append(args)
            raise APIError(503)
        with self.assertRaises(APIError):
            SheetsClient("id",lambda:"token",fail).append_raw([["x"]])
        self.assertEqual(len(self.calls),1)
