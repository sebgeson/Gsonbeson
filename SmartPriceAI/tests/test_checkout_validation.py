from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from src.checkout_validation import report

CASE = dict(brand="OSRAM", product_id="7506", quantity=2, postcode="12345",
            delivery_method="PostNord hemleverans", currency="SEK",
            approved_hosts=["ak24.se", "vorto.se"])
NOW = datetime(2026, 12, 13, 21, 40, tzinfo=timezone.utc)
BASE = dict({k: v for k, v in CASE.items() if k != "approved_hosts"},
            observed="2026-12-13T21:30:00Z", min_order_quantity=1,
            checkout_reviewed=True, stock="in_stock", vat_included=True,
            price="9", fees="0")
A = dict(BASE, source_url="https://www.ak24.se/example", shipping="100", total="118")
B = dict(BASE, source_url="https://vorto.se/example", shipping="149", total="167")


class CheckoutValidationTests(unittest.TestCase):
    def evidence(self, *rows):
        return report(CASE, rows, now=NOW)

    def test_orders_two_separate_verified_merchants(self):
        out = self.evidence(B, A)
        self.assertEqual(out["winner"]["merchant"], "ak24.se")
        self.assertEqual([offer["total"] for offer in out["offers"]], ["118", "167"])

    def test_known_checkout_fee_is_included_in_total(self):
        with_fee = dict(A, fees="5", total="123")
        self.assertEqual(self.evidence(with_fee, B)["winner"]["total"], "123")

    def test_incomplete_or_incomparable_quote_never_yields_a_winner(self):
        for fields, reason in [
            (dict(shipping=None), "price_shipping_or_fees_unconfirmed"),
            (dict(fees=None), "price_shipping_or_fees_unconfirmed"),
            (dict(total="117"), "subtotal_does_not_match_checkout"),
            (dict(observed="2026-12-11T21:30:00Z"), "stale_or_future"),
            (dict(observed="2026-12-13T22:30:00Z"), "stale_or_future"),
            (dict(observed="2026-12-13"), "timestamp_unconfirmed"),
            (dict(min_order_quantity=10), "minimum_order_unknown_or_exceeds_quantity"),
            (dict(delivery_method="Paketbox"), "basket_or_product_mismatch"),
            (dict(brand="Other"), "basket_or_product_mismatch"),
            (dict(stock=None), "stock_unconfirmed"),
            (dict(vat_included=False), "vat_unconfirmed"),
            (dict(checkout_reviewed=False), "checkout_not_reviewed"),
        ]:
            with self.subTest(fields=fields):
                out = self.evidence(dict(A, **fields), B)
                self.assertIsNone(out["winner"])
                self.assertEqual(out["outcomes"][0]["status"], reason)

    def test_same_merchant_cannot_be_counted_twice(self):
        out = self.evidence(A, dict(A, source_url="https://ak24.se/other"), B)
        self.assertIsNone(out["winner"])
        self.assertEqual(out["duplicate_merchants"], ["ak24.se"])

    def test_equal_totals_report_a_tie(self):
        self.assertEqual(self.evidence(A, dict(B, shipping="100", total="118"))["status"], "tie")

    def test_blocked_live_attempt_stays_visible_without_fallback_price(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "synthetic" / "both-blocked.json"
        evidence = json.loads(path.read_text(encoding="utf-8"))
        out = report(evidence["case"], evidence["observations"], now=NOW)
        self.assertEqual(out["offers"], [])
        self.assertIsNone(out["winner"])
        self.assertEqual([x["status"] for x in out["outcomes"]], ["fetch_blocked", "fetch_blocked"])

    def test_browser_api_does_not_fall_back_to_archived_prices(self):
        from examples.web_demo import application

        examples = Path(__file__).resolve().parents[1] / "examples"
        app = application(
            examples / "synthetic" / "home-delivery-pack.json",
            checkout_evidence=examples / "synthetic" / "both-blocked.json",
        )
        status = []
        response = b"".join(app(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=7506"},
            lambda code, headers: status.append(code),
        ))
        self.assertEqual(status, ["200 OK"])
        data = json.loads(response)
        self.assertEqual(data["offers"], [])
        self.assertEqual(data["checkout_status"], "insufficient_verified_merchants")
        self.assertEqual([x["status"] for x in data["checkout_outcomes"]], ["fetch_blocked"] * 2)

    def test_api_does_not_show_cause_or_ranking_for_unrelated_search(self):
        from src.web_api import create_app

        app = create_app(lambda: (), load_checkout_report=lambda: self.evidence(
            A, dict(B, checkout_reviewed=False),
        ))
        for query in ("q=wrong", "q=7506&currency=EUR",
                      "q=7506&quantity=2&postcode=12345&delivery_method=paketbox"):
            with self.subTest(query=query):
                data = json.loads(b"".join(app(
                    {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": query},
                    lambda *_: None,
                )))
                self.assertEqual(data["checkout_status"], "no_matching_checkout")
                self.assertEqual(data["checkout_outcomes"], [])
                self.assertEqual(data["offers"], [])

    def test_api_keeps_unranked_reason_for_matching_search(self):
        from src.web_api import create_app

        app = create_app(lambda: (), load_checkout_report=lambda: self.evidence(
            A, dict(B, checkout_reviewed=False),
        ))
        data = json.loads(b"".join(app(
            {"PATH_INFO": "/api/offers", "REQUEST_METHOD": "GET", "QUERY_STRING": "q=7506"},
            lambda *_: None,
        )))
        self.assertEqual(data["checkout_status"], "insufficient_verified_merchants")
        self.assertEqual(data["checkout_outcomes"][1],
                         {"merchant": "vorto.se", "status": "checkout_not_reviewed"})
