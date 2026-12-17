from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest

from examples.guided_checkout_review import collect, read_manual
from examples.manual_basket import collect_basket, normalize_basket, save_new
from examples.purchase_list_view import application


class CustomBasketTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 2, 45, tzinfo=timezone.utc)
        self.basket = json.loads((Path(__file__).resolve().parents[1] /
                                  "examples/custom-basket-example.json").read_bytes())
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.path = self.base / "basket.json"
        save_new(self.path, self.basket)

    def capture(self, name, shop="1", total="345"):
        goods = str(int(total) - 45)
        answers = iter([shop, "2026-12-14T02:43Z", "123 45", "3", "1", "4", "ja", "ja",
                        goods, "45", "0", total, "ja", "ja"])
        path = self.base / name
        save_new(path, collect(lambda _:next(answers), now=self.now, basket=self.basket))
        return path

    def serve(self, manual=()):
        app = application([], basket_file=self.path, manual_captures=manual, clock=lambda:self.now)
        out = []
        raw = app({"PATH_INFO": "/api/purchase-plan", "REQUEST_METHOD": "GET"},
                  lambda status, headers: out.append(status))
        return out[0], json.loads(b"".join(raw))

    def test_build_own_basket_and_do_not_overwrite(self):
        answers = iter(["123 45", "3", "DEMO-A100", "Exempelmärke A", "3",
                        "DEMO-B200", "Exempelmärke B", "1", "DEMO-C300", "Exempelmärke C", "4"])
        self.assertEqual(collect_basket(lambda _:next(answers)), normalize_basket(self.basket))
        with self.assertRaises(FileExistsError):
            save_new(self.path, {"unexpected": True})
        self.assertEqual(json.loads(self.path.read_bytes()), self.basket)

    def test_custom_comparison_with_zero_one_and_two_merchant_carts(self):
        code, blank = self.serve()
        self.assertEqual(code, "200 OK")
        self.assertEqual(blank["status"], "incomplete")
        self.assertEqual(blank["comparison_mode"], "custom_manual_basket")
        self.assertEqual(blank["options"], [])
        a = self.capture("a.json")
        _, one = self.serve([a])
        self.assertEqual(one["status"], "only_complete_option")
        b = self.capture("b.json", shop="2", total="333")
        _, both = self.serve([a,b])
        self.assertEqual(both["status"], "compared")
        self.assertEqual([x["total"] for x in both["options"]], ["333.00", "345.00"])
        self.assertEqual([x["evidence_origin"] for x in both["options"]], ["manual_checkout_review"]*2)
        self.assertEqual(both["gap_to_next_option"], "12.00")
        self.assertIsNone(both["saving_vs_separate_orders"])
        self.assertIsNone(both["separate_orders"]["total"])
        self.now += timedelta(days=2)
        _, stale = self.serve([a,b])
        self.assertEqual(stale["options"], [])

    def test_brand_size_postcode_missing_line_injection_and_duplicates_are_rejected(self):
        path = self.capture("a.json")
        record = json.loads(path.read_bytes())
        for field in ("brand", "quantity"):
            other = deepcopy(self.basket)
            other["items"]["DEMO-A100"][field] = "Other" if field=="brand" else 4
            with self.subTest(field=field), self.assertRaises(ValueError):
                read_manual(record, basket=other)
        for variant in (dict(self.basket, postcode="54321"),
                        dict(self.basket, items={"DEMO-A100":{"brand":"Exempelmärke A","quantity":3}})):
            with self.assertRaises(ValueError):
                read_manual(record, basket=variant)
        for sku in ("abc,xyz", "abc=4", "demo-a100", "https://evil.invalid?a=1"):
            with self.subTest(sku=sku), self.assertRaises(ValueError):
                normalize_basket(dict(self.basket, items=dict(self.basket["items"], **{sku:{"brand":"X","quantity":1}})))
        self.assertEqual(self.serve([path,path])[0], "422 Unprocessable Entity")
        with self.assertRaises(ValueError):
            application([self.path], basket_file=self.path)
        with self.assertRaises(ValueError):
            application([], basket_file=self.path, reviewed_capture=self.path)

    def test_prompt_refuses_if_identity_or_cart_content_not_confirmed(self):
        answers = iter(["1", "2026-12-14T02:43Z", "12345", "3", "1", "4", "nej"])
        with self.assertRaises(ValueError):
            collect(lambda _:next(answers), now=self.now, basket=self.basket)
