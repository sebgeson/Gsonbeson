import unittest
from providers.tinyfish import normalize
from src.engine import rank
from src.sheets import HEADERS, export_observations

class LiveReplay(unittest.TestCase):
    def test_dec8_observations(self):
        rows = []
        for retailer, price, shipping, stock, method in [
            ("Rearon",77,89,True,"pickup_point"),
            ("Rearon",77,169,True,"home"),
            ("Mekonomen",224,0,True,"store_pickup"),
            ("Autodoc","82.49",None,None,"")]:
            rows.append(dict(retailer=retailer, product_id="0451103314",
                price=price, shipping=shipping, fees=None, in_stock=stock,
                currency="SEK", vat_included=True, direct_verified=True,
                compatible=True, condition="new", delivery_method=method,
                observed_at="2026-12-08"))
        self.assertEqual(rank([normalize(r,"0451103314") for r in rows],"0451103314"),[])
        writes=[]
        self.assertEqual(export_observations(rows,lambda:HEADERS,writes.extend),4)
        self.assertTrue(all(r[2]=="0451103314" and r[6]=="" for r in writes))
