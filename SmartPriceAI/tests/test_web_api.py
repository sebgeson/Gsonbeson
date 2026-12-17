import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from src.checkout_validation import report
from src.web_api import create_app

class WebApiTests(unittest.TestCase):
    def test_api(self):
        app=create_app(lambda:[dict(product_id="ABC",verified=True,identity_match={"matched":True},total="10",currency="SEK",secret="hidden",evidence_origin="browser_checkout")])
        def request(path="/api/offers",query="",method="GET"):
            status=[]
            body=b"".join(app(dict(PATH_INFO=path,QUERY_STRING=query,REQUEST_METHOD=method),lambda s,h:status.append(s)))
            return status[0],json.loads(body)
        status,body=request(query="q=abc")
        self.assertEqual(status,"200 OK")
        self.assertEqual(len(body["offers"]),1)
        self.assertNotIn("secret",body["offers"][0])
        self.assertNotIn("evidence_origin",body["offers"][0])
        self.assertNotIn("goods_subtotal",body["offers"][0])
        self.assertNotIn("checkout_price_gap",body)
        self.assertEqual(request(query="currency=bad")[0],"400 Bad Request")
        self.assertEqual(request(method="POST")[0],"405 Method Not Allowed")
        self.assertEqual(request(path="/missing")[0],"404 Not Found")

    def test_incomplete_delivery_rows_do_not_hide_complete_offers(self):
        full = dict(product_id="DEMO-15", verified=True, identity_match={"matched": True},
                    currency="SEK", stock="in_stock", quantity=2, postcode="12345",
                    delivery_method="ombud", total="240")
        good = [full, dict(full, total="250")]

        def totals(rows, query="q=demo-15"):
            app = create_app(lambda: rows)
            response = b"".join(app(
                {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                lambda status, _headers: self.assertEqual(status, "200 OK"),
            ))
            return [row["total"] for row in json.loads(response)["offers"]]

        for field in ("quantity", "postcode", "delivery_method"):
            with self.subTest(field=field):
                partial = dict(full, total="100")
                partial.pop(field)
                self.assertEqual(totals([partial, *good]), ["240", "250"])
                self.assertEqual(totals([partial]), [])

        other_scope = dict(full, postcode="54321", total="100")
        self.assertEqual(totals([*good, other_scope]), [])
        self.assertEqual(totals([*good, other_scope],
                               "q=demo-15&quantity=2&postcode=12345&delivery_method=ombud"),
                         ["240", "250"])
        legacy = {key: value for key, value in full.items()
                  if key not in ("quantity", "postcode", "delivery_method")}
        self.assertEqual(totals([legacy]), ["240"])
        self.assertEqual(totals([legacy, *good]), [])

    def test_reviewed_evidence_labels_are_scoped_and_do_not_affect_ranking(self):
        path = Path(__file__).resolve().parents[1] / "examples/synthetic/article-a.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        clock = datetime(2031, 12, 14, 1, 29, tzinfo=timezone.utc)
        def request(query, rows=None, now=clock):
            app = create_app(lambda: [], load_checkout_report=lambda: report(
                data["case"], data["observations"] if rows is None else rows, now=now))
            return json.loads(b"".join(app(
                {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                lambda status, _headers: self.assertEqual(status, "200 OK"),
            )))
        offers = request("q=7506")["offers"]
        self.assertEqual([(o["total"], o["evidence_origin"]) for o in offers],
                         [("107.00", "browser_checkout"), ("134.00", "reviewed_checkout_image")])
        self.assertEqual(request("q=wrong")["offers"], [])
        self.assertEqual(request("q=7506", now=clock.replace(day=16))["offers"], [])
        for invalid in ("<script>arbitrary input</script>", {"browser_checkout": True}, None):
            with self.subTest(evidence=invalid):
                rows = [dict(o, evidence=invalid) for o in data["observations"]]
                result = request("q=7506", rows=rows)["offers"]
                self.assertEqual([o["total"] for o in result], ["107.00", "134.00"])
                self.assertTrue(all("evidence_origin" not in o for o in result))

    def test_checkout_breakdown_and_gap_use_verified_basket_totals(self):
        path = Path(__file__).resolve().parents[1] / "examples/synthetic/article-a.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        clock = datetime(2031, 12, 14, 1, 29, tzinfo=timezone.utc)
        def request(rows=None, query="q=7506", now=clock):
            app = create_app(lambda: [], load_checkout_report=lambda: report(
                data["case"], data["observations"] if rows is None else rows, now=now))
            return json.loads(b"".join(app(
                {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                lambda status, _headers: self.assertEqual(status, "200 OK"),
            )))
        first, second = data["observations"]
        response = request()
        self.assertEqual(response["checkout_price_gap"], "27.00")
        self.assertEqual([(r["goods_subtotal"], r["shipping"], r["fees"]) for r in response["offers"]],
                         [("62.00", "45.00", "0.00"), ("54.00", "80.00", "0.00")])
        cents = request([first, dict(second, fees="0.05", total="134.05")])
        self.assertEqual(cents["checkout_price_gap"], "27.05")
        tie = request([first, dict(second, shipping="53.00", total="107.00")])
        self.assertEqual(tie["checkout_status"], "tie")
        for unavailable in (tie, request([first]), request(query="q=wrong"),
                            request(query="q=7506&quantity=2&postcode=45000&delivery_method=PostNord+bemannat+ombud"),
                            request(now=clock.replace(day=16))):
            self.assertNotIn("checkout_price_gap", unavailable)

    def test_delivery_filter_fields_match_demo_api(self):
        from examples.web_demo import HTML

        for field in ("quantity", "postcode", "delivery_method"):
            self.assertIn(f'name="{field}"', HTML)
        path = Path(__file__).resolve().parents[1] / "examples/synthetic/article-a.json"
        fixture = json.loads(path.read_text(encoding="utf-8"))
        clock = datetime(2031, 12, 14, 1, 29, tzinfo=timezone.utc)
        app = create_app(lambda: [], load_checkout_report=lambda: report(
            fixture["case"], fixture["observations"], now=clock))
        def request(qs):
            status = []
            response = app({"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": qs},
                           lambda s, h: status.append(s))
            return status[0], json.loads(b"".join(response))
        scope = "q=7506&quantity=2&postcode=123+45&delivery_method=PostNord+bemannat+ombud"
        status, body = request(scope)
        self.assertEqual(status, "200 OK")
        self.assertEqual([o["total"] for o in body["offers"]], ["107.00", "134.00"])
        for variant in (scope.replace("quantity=2", "quantity=1"),
                        scope.replace("123+45", "45000"),
                        scope.replace("bemannat+ombud", "hemleverans")):
            with self.subTest(qs=variant):
                status, body = request(variant)
                self.assertEqual(status, "200 OK")
                self.assertEqual(body["checkout_status"], "no_matching_checkout")
                self.assertEqual(body["offers"], [])
        self.assertEqual(request("q=7506&postcode=12345")[0], "400 Bad Request")

    def test_fixture_unknown_total_stays_out_of_ranked_offers(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "synthetic" / "preliminary-only.json"
        current = json.loads(snapshot.read_text(encoding="utf-8"))[0]
        rows = [
            current,
            dict(current, price="45", identity_match={"matched": False}),
            dict(current, price="55", observed=None),
            dict(current, price="65", vat_included=None),
            dict(current, price="70", stock="out_of_stock"),
            dict(current, price="80", total="80", verified=False),
            dict(current, product_id="other"),
        ]
        status = []
        response = b"".join(create_app(lambda: iter(rows))(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=DEMO-F100"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        body = json.loads(response)
        self.assertEqual(body["offers"], [])
        self.assertEqual(len(body["preliminary"]), 1)
        self.assertEqual(body["preliminary"][0]["price"], "92")
        self.assertIsNone(body["preliminary"][0]["total"])

    def test_fixture_checkout_replay_excludes_cheaper_incomplete_offers(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "synthetic" / "verified-beside-preliminary.json"
        rows = json.loads(snapshot.read_text(encoding="utf-8"))
        status = []
        response = b"".join(create_app(lambda: rows)(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=DEMO-F100&currency=SEK"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        body = json.loads(response)
        self.assertEqual([(o["total"], o["shipping"], o["quantity"], o["postcode"]) for o in body["offers"]],
                         [("231", "47", 2, "12345")])
        self.assertEqual([o["price"] for o in body["preliminary"]], ["83", "80.29"])
        self.assertTrue(all(o["total"] is None for o in body["preliminary"]))

    def test_fixture_ranking_requires_comparable_delivery_scope(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "synthetic" / "delivery-scope.json"
        ak24, trodo = json.loads(snapshot.read_text(encoding="utf-8"))

        def call(rows, query="q=DEMO-R200"):
            status = []
            response = b"".join(create_app(lambda: rows)(
                {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                lambda s, h: status.append(s),
            ))
            return status[0], json.loads(response)

        status, body = call([ak24, trodo])
        self.assertEqual(status, "200 OK")
        self.assertEqual([o["total"] for o in body["offers"]], ["155"])
        self.assertEqual([o["total"] for o in body["preliminary"]], [None])

        # Synthetic rows exercise ordering without claiming another quote.
        comparable = dict(ak24, total="147")
        incompatible = dict(ak24, total="119", delivery_method="Pickup at store")
        self.assertEqual(call([ak24, comparable, incompatible])[1]["offers"], [])
        scope = "&quantity=1&postcode=123+45&delivery_method=PostNord+paketbox"
        body = call([ak24, comparable, incompatible, trodo, dict(trodo, postcode="11111")],
                    "q=DEMO-R200" + scope)[1]
        self.assertEqual(len(body["preliminary"]), 1)
        self.assertEqual([o["total"] for o in body["offers"]], ["147", "155"])
        self.assertEqual(call([ak24], "q=DEMO-R200&postcode=12345")[0], "400 Bad Request")

    def test_fixture_home_delivery_excludes_checkout_with_ambiguous_pack_size(self):
        from pathlib import Path

        document = Path(__file__).resolve().parents[1] / "examples" / "synthetic" / "home-delivery-pack.json"
        rows = list(reversed(json.loads(document.read_text(encoding="utf-8"))))
        status = []
        response = b"".join(create_app(lambda: rows)(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET",
             "QUERY_STRING": "q=7506&quantity=2&postcode=12345&delivery_method=PostNord+hemleverans"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        data = json.loads(response)
        self.assertEqual([o["source_url"].split("/")[2] for o in data["offers"]],
                         ["www.ak24.se"])
        self.assertEqual([o["total"] for o in data["offers"]], ["128"])
        self.assertEqual({o["price"] for o in data["preliminary"]}, {"7.28", "19", "28"})
        vorto = next(o for o in data["preliminary"] if "vorto.se" in o["source_url"])
        self.assertIsNone(vorto["total"])
        self.assertEqual(vorto["preliminary_reason"], "pack_quantity_unconfirmed_or_mismatch")
        self.assertNotIn("historical_checkout_total", vorto)
        self.assertEqual(next(o for o in rows if "vorto.se" in o["source_url"])["historical_checkout_total"], "181")
        self.assertTrue(all(o["total"] is None for o in data["preliminary"]))
