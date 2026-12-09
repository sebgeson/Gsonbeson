import json
import unittest
from src.automatic_offer_parser import parse

class ParserIdentityTests(unittest.TestCase):
    def test_typed_identity(self):
        product={"@type":"Product","mpn":"X","brand":{"name":"Bosch"},"sku":"X","offers":{"@type":"Offer","price":"10","priceCurrency":"SEK"}}
        row={"text":'<script type="application/ld+json">'+json.dumps(product)+'</script>'}
        self.assertEqual(parse(row,{"mpn":"X","brand":"Bosch"})["price"],"10")
        self.assertIsNone(parse(row,{"mpn":"X","brand":"Other"})["price"])
        self.assertIsNone(parse(row,{"gtin":"4006381333931"})["price"])
