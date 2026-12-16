from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest

from examples.guided_checkout_review import collect, read_manual
from examples.manual_basket import HOME_SERVICE, SERVICE, collect_basket, normalize_basket, save_new
from examples.purchase_list_view import application


class HomeDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
        self.basket = {"postcode": "12345", "delivery": HOME_SERVICE,
                       "items": {"ABC-1": {"brand": "Demo", "quantity": 2}}}
        self.record = {
            "merchant": "ak24.se", "observed": "2026-12-14T11:50:01Z",
            "postcode": "12345", "delivery": HOME_SERVICE, "currency": "SEK",
            "items": self.basket["items"], "vat_included": True, "checkout_available": True,
            "goods": "230", "shipping": "70", "fees": "0", "total": "300",
        }

    def request(self, record):
        with tempfile.TemporaryDirectory() as temp:
            basket = Path(temp) / "list.json"
            capture = Path(temp) / "capture.json"
            save_new(basket, self.basket)
            if record is not None:
                save_new(capture, record)
            app = application([], basket_file=basket, clock=lambda: self.now,
                              manual_captures=() if record is None else (capture,))
            status = []
            result = app({"PATH_INFO": "/api/purchase-plan", "REQUEST_METHOD": "GET"},
                         lambda code, headers: status.append(code))
            return status[0], json.loads(b"".join(result))

    def test_explicit_delivery_and_default_basket(self):
        answers = ("123 45", "1", "ABC-1", "Demo", "2")
        home = iter(answers)
        self.assertEqual(collect_basket(lambda _: next(home), delivery=HOME_SERVICE),
                         normalize_basket(self.basket))
        pickup = iter(answers)
        self.assertNotIn("delivery", collect_basket(lambda _: next(pickup)))
        for invalid in ("FedEx", "PostNord paketbox", None, [], False):
            with self.subTest(delivery=invalid), self.assertRaises(ValueError):
                normalize_basket(dict(self.basket, delivery=invalid))

    def test_verifies_home_without_comparing_or_guessing_split_order(self):
        code, result = self.request(self.record)
        self.assertEqual(code, "200 OK")
        self.assertEqual(result["delivery_method"], HOME_SERVICE)
        self.assertEqual(result["status"], "only_complete_option")
        self.assertEqual(result["options"][0]["total"], "300.00")
        self.assertEqual(result["options"][0]["evidence_origin"], "manual_checkout_review")
        self.assertIsNone(result["saving_vs_separate_orders"])
        self.assertIsNone(result["separate_orders"]["total"])
        self.assertEqual(result["capture_coverage"]["merchants"],
                         [{"merchant": "ak24.se", "status": "verified"}])
        self.assertTrue(result["capture_coverage"]["complete"])
        self.assertFalse(self.request(None)[1]["capture_coverage"]["complete"])

    def test_wrong_merchant_delivery_postcode_or_totals_fail_closed(self):
        for changed in ({"merchant": "mekanika.se"}, {"merchant": "ak24.se.evil.invalid"},
                        {"delivery": SERVICE}, {"delivery": "PostNord paketbox"},
                        {"postcode": "12346"}, {"shipping": "71"}, {"vat_included": False}):
            with self.subTest(changed=changed):
                self.assertEqual(self.request(dict(self.record, **changed))[0], "422 Unprocessable Entity")
        pickup = dict(self.basket)
        del pickup["delivery"]
        with self.assertRaises(ValueError):
            read_manual(dict(self.record, delivery=SERVICE), basket=pickup)

    def test_expired_and_future_home_quotes_are_not_shown(self):
        for offset in (-timedelta(days=2), timedelta(seconds=1)):
            with self.subTest(offset=offset):
                _, result = self.request(dict(self.record, observed=(self.now + offset).isoformat()))
                self.assertEqual(result["options"], [])
                self.assertEqual(result["capture_coverage"]["merchants"],
                                 [{"merchant": "ak24.se", "status": "stale_or_future"}])

    def test_collect_chooses_only_ak24_and_attests_exact_delivery(self):
        answers = iter(("1", self.record["observed"], "12345", "2", "ja", "ja",
                        "230", "70", "0", "300", "ja", "ja"))
        prompts = []
        def ask(question):
            prompts.append(question)
            return next(answers)
        result = collect(ask, now=self.now, basket=self.basket)
        self.assertEqual(result["merchant"], "ak24.se")
        self.assertEqual(result["delivery"], HOME_SERVICE)
        self.assertEqual(prompts[0], "Butik (1 AK24): ")
        self.assertTrue(any("Leverans hem eller till företaget" in prompt for prompt in prompts))
        for answers in (iter(("2",)), iter(("1", self.record["observed"], "12345", "2", "ja", "nej"))):
            with self.assertRaises(ValueError):
                collect(lambda _: next(answers), now=self.now, basket=self.basket)
