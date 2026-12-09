import unittest
import json
from src.automatic_offer_parser import parse

class ParserTests(unittest.TestCase):
    def test_schema(self):
        p={"@type":"Product","mpn":"221-413","name":"Wago 50 pcs","offers":{"@type":"Offer","price":"48.83","priceCurrency":"EUR","priceSpecification":{"valueAddedTaxIncluded":False}}}
        row={"text":'<script type="application/ld+json">'+json.dumps(p)+'</script>'}
        r=parse(row,{"product_id":"221-413","pack_size":50})
        self.assertEqual(r["price"],"48.83")
        self.assertEqual(r["variant"],"50")
        self.assertFalse(r["vat_included"])
        self.assertIsNone(r["shipping"])
        self.assertIsNone(parse(row,{"product_id":"221-413","pack_size":10})["price"])
    def test_cleaned_live_shape(self):
        r=parse({"title":"Connector Wago 221-413 (50 pcs)","text":"<p>TRADE CUSTOMERS ONLY</p><p>Connector Wago 221-413, pack of 50.</p>"},{"product_id":"221-413","pack_size":50})
        self.assertEqual(r["variant"],"50")
        self.assertIsNone(r["price"])
        self.assertIsNone(r["product_id"])
    def test_metadata(self):
        r=parse({"text":'<meta itemprop="mpn" content="X"><meta itemprop="price" content="12"><meta itemprop="priceCurrency" content="SEK">'},{"product_id":"X"})
        self.assertEqual(r["price"],"12")
        self.assertIsNone(r["vat_included"])
