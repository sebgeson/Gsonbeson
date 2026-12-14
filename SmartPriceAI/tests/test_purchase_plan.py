from copy import deepcopy
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from src.cli import main
from src.purchase_plan import plan_checkout_list


class PurchasePlanTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / "examples/s80-postnord-kassaprov-2026-12-14.json"
        self.observed = json.loads(source.read_text(encoding="utf-8"))
        self.now = datetime(2026, 12, 14, 1, 29, tzinfo=timezone.utc)
        # A fictional second SKU, not a second known retailer price.
        self.synthetic = {
            "case": dict(self.observed["case"], product_id="SYNTHETIC-OTHER", quantity=1),
            "observations": [dict(self.observed["observations"][0], product_id="SYNTHETIC-OTHER",
                                  quantity=1, order_quantity=1, price="50.10", shipping="39.00",
                                  fees="0.05", total="89.15")],
        }

    def test_selects_lowest_verified_separate_orders_and_counts_both_freights(self):
        answer = plan_checkout_list([self.observed, self.synthetic], now=self.now)
        self.assertEqual(answer["status"], "complete")
        self.assertEqual(answer["pricing_model"], "separate_orders_only")
        self.assertEqual(answer["total"], "152.15")
        self.assertEqual(answer["verified_subtotal"],
                         {"goods": "74.10", "shipping": "78.00", "fees": "0.05", "total": "152.15"})
        self.assertEqual([x["offer"]["merchant"] for x in answer["items"]], ["mekanika.se"] * 2)
        self.assertEqual([x["verified_merchants"] for x in answer["items"]], [2, 1])

    def test_two_real_articles_still_do_not_assume_shared_freight(self):
        source = Path(__file__).resolve().parents[1] / "examples/s80-postnord-r5w-2026-12-14.json"
        r5w = json.loads(source.read_text(encoding="utf-8"))
        answer = plan_checkout_list([self.observed, r5w],
                                    now=datetime(2026, 12, 14, 1, 47, tzinfo=timezone.utc))
        self.assertEqual(answer["pricing_model"], "separate_orders_only")
        self.assertEqual([(item["product_id"], item["offer"]["total"]) for item in answer["items"]],
                         [("7506", "63.00"), ("5007", "61.00")])
        self.assertEqual(answer["verified_subtotal"],
                         {"goods": "46.00", "shipping": "78.00", "fees": "0.00", "total": "124.00"})

    def test_no_full_total_when_any_article_unverified(self):
        self.synthetic["observations"][0]["checkout_reviewed"] = False
        answer = plan_checkout_list([self.observed, self.synthetic], now=self.now)
        self.assertEqual(answer["status"], "incomplete")
        self.assertIsNone(answer["total"])
        self.assertEqual(answer["missing_articles"], ["SYNTHETIC-OTHER"])
        self.assertEqual(answer["verified_subtotal"]["total"], "63.00")
        self.assertEqual(answer["items"][1]["outcomes"][0]["status"], "checkout_not_reviewed")

    def test_stale_evidence_returns_no_total_or_fake_zero(self):
        answer = plan_checkout_list([self.observed, self.synthetic], now=self.now + timedelta(days=2))
        self.assertIsNone(answer["total"])
        self.assertIsNone(answer["verified_subtotal"])
        self.assertEqual(len(answer["missing_articles"]), 2)

    def test_does_not_mix_currency_postcode_or_delivery(self):
        for field, value in (("currency", "NOK"), ("postcode", "45000"), ("delivery_method", "Hemleverans")):
            with self.subTest(field=field):
                variant = deepcopy(self.synthetic)
                variant["case"][field] = variant["observations"][0][field] = value
                with self.assertRaisesRegex(ValueError, "same currency"):
                    plan_checkout_list([self.observed, variant], now=self.now)

    def test_same_zip_with_space_is_comparable_not_a_separate_scope(self):
        self.synthetic["case"]["postcode"] = self.synthetic["observations"][0]["postcode"] = "455 30"
        self.assertEqual(plan_checkout_list([self.observed, self.synthetic], now=self.now)["total"], "152.15")

    def test_duplicate_article_rejected_instead_of_double_counted(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            plan_checkout_list([self.observed, self.observed], now=self.now)
        duplicate = deepcopy(self.observed)
        duplicate["case"]["product_id"] = " 7506 "
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            plan_checkout_list([self.observed, duplicate], now=self.now)

    def test_unknown_freight_and_minimum_order_cannot_fill_missing_article(self):
        for update, reason in (
            ({"shipping": None}, "price_shipping_or_fees_unconfirmed"),
            ({"minimum_goods_total": "200.00"}, "basket_below_minimum_goods_total"),
            ({"units_per_order_item": 10}, "pack_quantity_unconfirmed_or_mismatch"),
        ):
            with self.subTest(update=update):
                variant = deepcopy(self.synthetic)
                variant["observations"][0].update(update)
                answer = plan_checkout_list([self.observed, variant], now=self.now)
                self.assertIsNone(answer["total"])
                self.assertEqual(answer["items"][1]["outcomes"][0]["status"], reason)

    def test_sub_cent_amount_does_not_get_silently_rounded(self):
        self.synthetic["observations"][0].update(fees="0.055", total="89.155")
        with self.assertRaisesRegex(ValueError, "sub-cent"):
            plan_checkout_list([self.observed, self.synthetic], now=self.now)

    def test_equal_totals_report_all_tied_merchants(self):
        other = self.observed["observations"][1]
        other.update(shipping="44.00", total="63.00")
        one = plan_checkout_list([self.observed], now=self.now)["items"][0]
        self.assertEqual(one["comparison_status"], "tie")
        self.assertEqual(one["tied_merchants"], ["mekanika.se", "oljemagasinet.se"])

    def test_cli_partial_result_returns_exit_2_without_network_or_database(self):
        self.synthetic["observations"] = []
        with tempfile.TemporaryDirectory() as parent:
            path = Path(parent) / "missing.json"
            path.write_text(json.dumps(self.synthetic), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(io.StringIO()), patch("src.cli.TinyFishClient") as provider:
                status = main(["--db", str(Path(parent) / "not-created.db"), "review-list", str(path)])
            self.assertEqual(status, 2)
            self.assertIsNone(json.loads(output.getvalue())["total"])
            provider.assert_not_called()
            self.assertFalse((Path(parent) / "not-created.db").exists())
