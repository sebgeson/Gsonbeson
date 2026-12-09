import unittest
from src.live_offers import tinyfish_fetch, reference_verifier

class Client:
    def fetch(self, urls):
        return {"results":[{"url":urls[0],"final_url":urls[0],"text":"fixture"}],"errors":[]}

class LiveTests(unittest.TestCase):
    def test_adapter(self):
        f=tinyfish_fetch(Client(),lambda r,c:{"product_id":"X"},["example.org"])
        self.assertEqual(f("tinyfish",{"offer_url":"https://example.org/p"})["data"]["product_id"],"X")
        with self.assertRaises(ValueError):
            f("tinyfish",{"offer_url":"https://other.org/p"})
    def test_reference(self):
        offer=dict(product_id="X",variant="50",currency="SEK",stock="in_stock",vat_included=True,price="10",shipping="2",total="12",source_url="https://example.org/p")
        ref={**offer,"source_url":"https://reference.org/p","reviewed":True}
        verify=reference_verifier({"a":ref})
        self.assertTrue(verify({"id":"a"},offer))
        self.assertFalse(verify({"id":"a"},{**offer,"shipping":None}))
        self.assertFalse(verify({"id":"a"},{**offer,"variant":"10"}))
