from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from examples.catalog_search import MAX_QUERIES, checked_snapshot, discover, select_hits
from examples.manual_basket import HOME_SERVICE
from examples.shopping_workflow import Session, run
from providers.http_clients import APIError


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.basket = {"postcode": "12345", "items": {"Q42": {"brand": "Testrak", "quantity": 19}}}
        self.t = datetime(2026, 12, 14, 8, tzinfo=timezone.utc)

    def test_selects_public_links_only_preserves_no_prices_or_variants(self):
        responses = {"results": [
            {"url": "https://mekanika.se/produkt/testrak-q42?session=x#p",
             "title": "Testrak Q42 3 kr", "price": "3"},
            {"url": "https://mekanika.se/produkt/testrak-q42", "title": "Testrak Q42"},
            {"url": "www.mekanika.se/kategori/n", "title": "Testrak test", "snippet": "Testrak Q42"},
            {"url": "https://mekanika.se/produkt/testrak-q42-2bl", "title": "Testrak Q42-2BL"},
            {"url": "https://mekanika.se/produkt/minibox", "title": "Testrak minibox", "snippet": "Innehåll: Q42"},
            {"url": "https://mekanika.se/produkt/kq42", "title": "Testrak KQ42"},
            {"url": "https://mekanika.se/produkt/q42-other", "title": "Annat Q42"},
            {"url": "https://evil.invalid/produkt/testrak-q42", "title": "Testrak Q42"},
            {"url": "https://mekanika.se@evil.invalid/testrak-q42", "title": "Testrak Q42"},
            {"url": "https://mekanika.se:8443/testrak-q42", "title": "Testrak Q42"},
            {"url": "https://mekanika.se/checkout/q42", "title": "Testrak Q42"},
        ]}
        self.assertEqual(select_hits(responses,"mekanika.se","q42","Testrak"), [
            {"url":"https://mekanika.se/produkt/testrak-q42", "kind":"direct_candidate"},
            {"url":"https://www.mekanika.se/kategori/n", "kind":"page_mention"},
        ])

    def test_known_retailer_prefix_stays_a_weak_category_hint(self):
        row={"url":"https://www.mekanika.se/tillbehor/16/test", "title":"Testartiklar",
             "snippet":"Testrak testartikel GL-64210"}
        self.assertEqual(select_hits({"results":[row]}, "mekanika.se","64210","Testrak")[0]["kind"],
                         "page_mention")
        self.assertEqual(select_hits({"results":[dict(row,snippet="Testrak GL-64210X")]},
                                     "mekanika.se","64210","Testrak"), [])

    def test_query_sends_no_quantity_postcode_and_never_uses_another_store(self):
        seen = []
        def search(q):
            seen.append(q)
            return {"results":[]}
        data = discover(dict(self.basket, delivery=HOME_SERVICE),search,clock=lambda:self.t)
        self.assertEqual(seen, ['site:ak24.se "Testrak" "q42"'])
        self.assertEqual(data["rows"][0]["status"],"no_match")

    def test_no_key_rate_or_denial_do_not_repeat_network_calls(self):
        missing=discover(self.basket,clock=lambda:self.t)
        self.assertEqual({r["status"] for r in missing["rows"]},{"not_configured"})
        for code,expected in [(429,"rate_limited"),(401,"provider_unavailable"),(402,"provider_unavailable")]:
            seen=[]
            def search(q):
                seen.append(q)
                raise APIError(code)
            self.assertEqual({r["status"] for r in discover(self.basket,search,clock=lambda:self.t)["rows"]},
                             {expected})
            self.assertEqual(len(seen),1)

    def test_bounded_calls_and_time_and_empty_response(self):
        basket = dict(self.basket, items={str(i):{"brand":"Demo", "quantity":1} for i in range(25)})
        queries=[]
        def search(q):
            queries.append(q)
            return {"not_a_result":True}
        output=discover(basket,search,clock=lambda:self.t)
        self.assertEqual(len(queries), MAX_QUERIES)
        self.assertEqual(output["rows"][0]["status"],"provider_error")
        self.assertEqual(output["rows"][-1]["status"],"budget_reached")
        clock=iter((0,25,25))
        self.assertEqual({r["status"] for r in discover(self.basket,search,clock=lambda:self.t,
                                                         timer=lambda:next(clock))["rows"]},
                         {"budget_reached"})

    def test_snapshot_rejects_bad_urls_and_expiry(self):
        response={"results":[{"url":"https://mekanika.se/produkt/testrak-q42","title":"Testrak Q42"}]}
        data=discover(self.basket,lambda q:response,clock=lambda:self.t)
        self.assertEqual(checked_snapshot(data,self.basket,now=self.t)["state"],"catalog_only")
        self.assertEqual(checked_snapshot(data,self.basket,now=self.t+timedelta(days=2))["state"],"stale")
        self.assertEqual(checked_snapshot(data,dict(self.basket,postcode="24680"),now=self.t)["state"],
                         "scope_changed")
        for bad in (None,"https://wrong.invalid/catalog","javascript:alert(1)"):
            data["rows"][0]["hits"][0]["url"]=bad
            with self.assertRaises(ValueError):
                checked_snapshot(data,self.basket,now=self.t)

    def test_workflow_catalog_never_creates_checkout_or_changes_existing_ranking(self):
        with tempfile.TemporaryDirectory() as d:
            session=Session(Path(d)/"session")
            session.start(self.basket)
            def request():
                status=[]
                payload=session.app(clock=lambda:self.t)({"PATH_INFO":"/api/purchase-plan","REQUEST_METHOD":"GET"},
                    lambda code,headers:status.append(code))
                self.assertEqual(status,["200 OK"])
                return json.loads(b"".join(payload))
            self.assertEqual(request()["catalog"]["state"],"not_run")
            receipt={"merchant":"mekanika.se","observed":self.t.isoformat(),"delivery":"PostNord bemannat ombud",
                     "items":self.basket["items"],"postcode":"12345","currency":"SEK","vat_included":True,"checkout_available":True,
                     "goods":"100","shipping":"20","fees":"0","total":"120"}
            session.save_review(receipt,self.basket)
            before=request()
            seen=[]
            def search(q):
                seen.append(q)
                return {"results":[{"url":"https://mekanika.se/produkt/testrak-q42",
                                    "title":"Testrak Q42 1 kr","price":"1"}]}
            with patch("examples.catalog_search.datetime") as wall:
                wall.now.return_value=self.t
                inputs=iter(("4","0"))
                self.assertEqual(run(session,lambda _:next(inputs),say=lambda x:None,get_search=lambda:search),0)
            after=request()
            self.assertEqual(len(seen),2)
            self.assertEqual(after["catalog"]["rows"][0]["hits"][0]["kind"],"direct_candidate")
            self.assertEqual(before["options"],after["options"])
            self.assertEqual(after["best_options"][0]["total"],"120.00")
            session.catalog_path.write_text("{",encoding="utf-8")
            self.assertEqual(request()["catalog"]["state"],"invalid")
            self.assertEqual(request()["best_options"],before["best_options"])
