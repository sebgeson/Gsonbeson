import json
import sqlite3
import unittest
from src.automatic_offer_parser import parse
from src.unified_pipeline import execute
from src.web_api import create_app

class WebEndToEndTests(unittest.TestCase):
    def test_parser_pipeline_api(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        case=dict(id="1",country="SE",product_id="X",mpn="X",brand="Bosch",price=10,shipping=2,currency="SEK")
        providers=[dict(id=i,approved=True,available=True,currency="SEK",score=s,max_cost=".1") for i,s in [("a",90),("b",80)]]
        def fetch(pid,c):
            product={"@type":"Product","mpn":"X","brand":"Bosch" if pid=="b" else "Other","offers":{"@type":"Offer","price":"10","priceCurrency":"SEK","priceSpecification":{"valueAddedTaxIncluded":True}}}
            data=parse({"text":'<script type="application/ld+json">'+json.dumps(product)+'</script>'},c)
            # Explicit synthetic shipping evidence; not inferred by parser.
            data.update(shipping="2",shipping_vat_included=True)
            return dict(data=data,source_url="https://example.org",observed="2026-12-09")
        outcome=execute([case],providers,fetch,lambda c,o:True,db=db,suite_id="web",policy_id="test",countries=["SE"],currency="SEK",budget=".2",cost_target=1,latency_target=2,strict_identity=True)
        decision=outcome["decisions"][0]
        self.assertEqual(decision["provider"],"b")
        app=create_app(lambda:[decision["result"]])
        status=[]
        response=b"".join(app(dict(PATH_INFO="/api/offers",QUERY_STRING="q=X&currency=SEK",REQUEST_METHOD="GET"),lambda s,h:status.append(s)))
        self.assertEqual(status,["200 OK"])
        self.assertEqual(json.loads(response)["offers"][0]["total"],"12")
