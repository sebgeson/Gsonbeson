import unittest, sqlite3, json
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from src.international import Quote,Charge
from src.currency import Rate
from src.international_store import HEADERS,queue_for,store_quotes
from providers.http_clients import InternationalSheetsClient

class InternationalStoreTests(unittest.TestCase):
    def test_destination_and_retry(self):
        day=date(2026,12,8)
        rates={"EUR":Rate("EUR",D(11),day,"fixture"),"SEK":Rate("SEK",D(1),day,"fixture")}
        p=Charge(D(10),"EUR",True)
        z=Charge(D(0),"SEK",True)
        q=Quote("001","A","DE","SE","home",p,p,z,z,"https://example.com",day,True,True,True,True,True)
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        queue=queue_for(db,"test")
        store_quotes(db,[q,q,replace(q,destination="NO")],rates,day,queue)
        self.assertEqual(db.execute("select count(*) from international_observations").fetchone()[0],2)
        sheet=[list(HEADERS)]
        self.assertEqual(queue.drain(lambda:sheet,sheet.extend),2)
        self.assertEqual(queue.drain(lambda:sheet,sheet.extend),0)
        self.assertEqual({r[5] for r in sheet[1:]},{"SE","NO"})
        self.assertEqual(sheet[1][2],"001")
        self.assertEqual(json.loads(sheet[1][20])["fees"]["currency"],"SEK")
        self.assertEqual(sheet[1][16],"220")
    def test_transport(self):
        calls=[]
        def transport(*args):
            calls.append(args)
            return {"values":[]}
        c=InternationalSheetsClient("test",lambda:"token",transport)
        c.read_rows()
        c.append_raw([["x"]])
        self.assertIn("International%20Observations",calls[0][1])
        self.assertIn("valueInputOption=RAW",calls[1][1])
