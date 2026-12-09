import unittest
from src.benchmark_adapters import tinyfish_probe, anchor_probe

class Client:
    def search(self, query):
        return {"results":[{"title":"Bosch 0451103314","url":"https://example.org/a"},{"title":"04511033140","url":"https://example.org/b"}]}

class AdapterTests(unittest.TestCase):
    def test_retrieval(self):
        r = tinyfish_probe(Client(),{"id":"P01","query":"Bosch","product_id":"0451103314"})
        self.assertEqual(r["candidate_matches"],["https://example.org/a"])
        self.assertIsNone(r["product_id"])
        self.assertIsNone(r["price"])
    def test_anchor(self):
        r = anchor_probe("shopping",lambda q:{"graded":[{"slug":"a","score":80}],"registry":[{"name":"b"}]})
        self.assertEqual((r["count"],r["graded_count"],r["unique_count"]),(2,1,2))
