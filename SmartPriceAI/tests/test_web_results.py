import unittest
from src.web_results import results

class WebResultsTests(unittest.TestCase):
    def test_filter_and_sort(self):
        base=dict(verified=True,identity_match={"matched":True},currency="SEK",product_id="ABC")
        offers=[dict(base,total="20"),dict(base,total="9"),dict(base,total="1",verified=False),dict(base,total="2",identity_match={"matched":False}),dict(base,total="3",currency="EUR"),dict(base,total="4",stock="out_of_stock"),dict(base,total="NaN")]
        self.assertEqual([x["total"] for x in results(offers,currency="SEK",query="abc")],["9","20"])
        self.assertEqual(results(offers,currency="SEK",query="xyz"),[])
