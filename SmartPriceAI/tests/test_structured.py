import unittest
import json
from providers.structured import structured

class StructuredTests(unittest.TestCase):
    def setUp(self):
        self.product={"@type":"Product","gtin13":"1234567890123","offers":{"@type":"Offer","price":"199.00","priceCurrency":"SEK","availability":"https://schema.org/InStock"}}
        self.url="https://rearon.se/test"
    def rows(self,doc=None,extra=""):
        html='<script type="application/ld+json">'+json.dumps(doc if doc is not None else self.product)+'</script>'+extra
        return structured([{"url":self.url,"html":html}],"1234567890123")
    def test_jsonld(self):
        row=self.rows()[0]
        self.assertTrue(row["in_stock"])
        self.assertIsNone(row["vat_included"])
        self.assertIsNone(row["shipping"])
        self.assertFalse(row["direct_verified"])
    def test_graph(self):
        self.assertEqual(len(self.rows({"@graph":[self.product]})),1)
    def test_conflict(self):
        self.assertEqual(self.rows(extra='<meta property="product:price:amount" content="299">'),[])
    def test_wrong_id(self):
        self.product["gtin13"]="999"
        self.assertEqual(self.rows(),[])
    def test_wrong_host(self):
        self.url="https://rearon.se.example.com/test"
        self.assertEqual(self.rows(),[])
    def test_aggregate(self):
        self.product["offers"]["@type"]="AggregateOffer"
        self.assertEqual(self.rows(),[])
    def test_fallback(self):
        rows=structured([{"url":self.url,"text":"# Oljefilter BOSCH 0 451 103 314\n77 kr\ninkl. moms 25%\nI lager"}],"0451103314")
        self.assertEqual(rows[0]["extraction"],"retailer_fallback")
