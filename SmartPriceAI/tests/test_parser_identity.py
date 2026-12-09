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

    def test_condition(self):
        product={"@type":"Product","mpn":"X","brand":"Bosch","itemCondition":"https://schema.org/NewCondition","offers":{"@type":"Offer","price":"10","priceCurrency":"SEK"}}
        case={"mpn":"X","brand":"Bosch","condition":"new"}
        def run():
            return parse({"text":'<script type="application/ld+json">'+json.dumps(product)+'</script>'},case)
        self.assertEqual(run()["condition"],"new")
        product["offers"]["itemCondition"]="https://schema.org/UsedCondition"
        self.assertIsNone(run()["price"])
