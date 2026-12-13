import json
import unittest
from src.web_api import create_app

class WebApiTests(unittest.TestCase):
    def test_api(self):
        app=create_app(lambda:[dict(product_id="ABC",verified=True,identity_match={"matched":True},total="10",currency="SEK",secret="hidden")])
        def request(path="/api/offers",query="",method="GET"):
            status=[]
            body=b"".join(app(dict(PATH_INFO=path,QUERY_STRING=query,REQUEST_METHOD=method),lambda s,h:status.append(s)))
            return status[0],json.loads(body)
        status,body=request(query="q=abc")
        self.assertEqual(status,"200 OK")
        self.assertEqual(len(body["offers"]),1)
        self.assertNotIn("secret",body["offers"][0])
        self.assertEqual(request(query="currency=bad")[0],"400 Bad Request")
        self.assertEqual(request(method="POST")[0],"405 Method Not Allowed")
        self.assertEqual(request(path="/missing")[0],"404 Not Found")

    def test_s80_unknown_total_stays_out_of_ranked_offers(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "s80_alpha_observations.json"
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
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=95002400"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        body = json.loads(response)
        self.assertEqual(body["offers"], [])
        self.assertEqual(len(body["preliminary"]), 1)
        self.assertEqual(body["preliminary"][0]["price"], "89")
        self.assertIsNone(body["preliminary"][0]["total"])

    def test_s80_checkout_replay_excludes_cheaper_incomplete_offers(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "s80_alpha_checkout_2026-12-13.json"
        rows = json.loads(snapshot.read_text(encoding="utf-8"))
        status = []
        response = b"".join(create_app(lambda: rows)(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=95002400&currency=SEK"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        body = json.loads(response)
        self.assertEqual([(o["total"], o["shipping"], o["quantity"], o["postcode"]) for o in body["offers"]],
                         [("277", "99", 2, "45530")])
        self.assertEqual([o["price"] for o in body["preliminary"]], ["82", "81.49"])
        self.assertTrue(all(o["total"] is None for o in body["preliminary"]))

    def test_s80_hose_ranking_requires_comparable_delivery_scope(self):
        from pathlib import Path

        snapshot = Path(__file__).resolve().parents[1] / "examples" / "s80_alpha_brake_hose_2026-12-13.json"
        ak24, trodo = json.loads(snapshot.read_text(encoding="utf-8"))

        def call(rows, query="q=6T46720"):
            status = []
            response = b"".join(create_app(lambda: rows)(
                {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                lambda s, h: status.append(s),
            ))
            return status[0], json.loads(response)

        status, body = call([ak24, trodo])
        self.assertEqual(status, "200 OK")
        self.assertEqual([o["total"] for o in body["offers"]], ["153"])
        self.assertEqual([o["total"] for o in body["preliminary"]], [None])

        # Synthetic rows exercise ordering without claiming another quote.
        comparable = dict(ak24, total="145")
        incompatible = dict(ak24, total="119", delivery_method="Pickup at store")
        self.assertEqual(call([ak24, comparable, incompatible])[1]["offers"], [])
        scope = "&quantity=1&postcode=455+30&delivery_method=PostNord+paketbox"
        body = call([ak24, comparable, incompatible, trodo, dict(trodo, postcode="11111")],
                    "q=6T46720" + scope)[1]
        self.assertEqual(len(body["preliminary"]), 1)
        self.assertEqual([o["total"] for o in body["offers"]], ["145", "153"])
        self.assertEqual(call([ak24], "q=6T46720&postcode=45530")[0], "400 Bad Request")

    def test_s80_osram_archive_excludes_checkout_with_ambiguous_pack_size(self):
        from pathlib import Path

        document = Path(__file__).resolve().parents[1] / "examples" / "s80_alpha_lamps_2026-12-13.json"
        rows = list(reversed(json.loads(document.read_text(encoding="utf-8"))))
        status = []
        response = b"".join(create_app(lambda: rows)(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET",
             "QUERY_STRING": "q=7506&quantity=2&postcode=45530&delivery_method=PostNord+hemleverans"},
            lambda s, h: status.append(s),
        ))
        self.assertEqual(status, ["200 OK"])
        data = json.loads(response)
        self.assertEqual([o["source_url"].split("/")[2] for o in data["offers"]],
                         ["www.ak24.se"])
        self.assertEqual([o["total"] for o in data["offers"]], ["118"])
        self.assertEqual({o["price"] for o in data["preliminary"]}, {"5.28", "9", "25"})
        vorto = next(o for o in data["preliminary"] if "vorto.se" in o["source_url"])
        self.assertIsNone(vorto["total"])
        self.assertEqual(vorto["preliminary_reason"], "pack_quantity_unconfirmed_or_mismatch")
        self.assertNotIn("historical_checkout_total", vorto)
        self.assertEqual(next(o for o in rows if "vorto.se" in o["source_url"])["historical_checkout_total"], "167")
        self.assertTrue(all(o["total"] is None for o in data["preliminary"]))
