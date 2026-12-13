import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from src.checkout_validation import report


class PostNordCheckoutCapture(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/s80_postnord_checkout_capture_2026-12-13.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.clock = datetime(2026, 12, 13, 22, 23, tzinfo=timezone.utc)

    def verify(self, now=None):
        return report(self.data["case"], self.data["observations"], now=now or self.clock)

    def test_actual_capture_keeps_vorto_cost_for_audit_but_does_not_rank(self):
        result = self.verify()
        self.assertEqual(self.data["observations"][1]["total"], "117.00")
        self.assertEqual([q["total"] for q in result["offers"]], ["63.00"])
        self.assertEqual(result["status"], "insufficient_verified_merchants")
        self.assertIsNone(result["winner"])
        self.assertEqual(result["outcomes"][1]["status"], "pack_quantity_unconfirmed_or_mismatch")

    def test_known_multipack_or_bad_type_still_cannot_compare(self):
        raw = copy.deepcopy(self.data["observations"][1])
        for count in (10, 0, "1", True, None):
            with self.subTest(count=count):
                self.data["observations"][1] = dict(raw, units_per_order_item=count,
                                                    min_order_quantity=1, checkout_reviewed=True)
                self.assertIsNone(self.verify()["winner"])

    def test_confirmed_single_pack_still_requires_independent_review(self):
        self.data["observations"][1].update(units_per_order_item=1, min_order_quantity=1)
        self.assertEqual(self.verify()["outcomes"][1]["status"], "checkout_not_reviewed")

    def test_hypothetical_confirmation_keeps_comparison_scope(self):
        self.data["observations"][1].update(units_per_order_item=1, min_order_quantity=1,
                                            checkout_reviewed=True)
        self.assertEqual(self.verify()["winner"]["merchant"], "mekanika.se")
        self.data["observations"][1]["delivery_method"] = "PostNord paketbox"
        self.assertIsNone(self.verify()["winner"])

    def test_saved_capture_will_expire(self):
        later = self.clock.replace(day=15)
        self.assertEqual(self.verify(now=later)["offers"], [])

    def test_exact_two_pack_can_rank_as_two_physical_lamps(self):
        row = self.data["observations"][1]
        row.update(units_per_order_item=2, order_quantity=1, min_order_quantity=1,
                   checkout_reviewed=True, price="19.00", shipping="69.00", total="88.00")
        result = self.verify()
        self.assertEqual(result["status"], "compared")
        self.assertEqual(result["offers"][1]["total"], "88.00")
        self.assertEqual(result["offers"][1]["price"], "9.50")
        self.assertEqual(result["offers"][1]["order_unit_price"], "19.00")
        row["min_order_quantity"] = 2
        self.assertEqual(self.verify()["outcomes"][1]["status"], "minimum_order_unknown_or_exceeds_quantity")

    def test_display_currency_cannot_replace_settlement_currency(self):
        row = self.data["observations"][1]
        row.update(units_per_order_item=1, min_order_quantity=1,
                   checkout_reviewed=True, settlement_currency="EUR")
        self.assertEqual(self.verify()["outcomes"][1]["status"], "settlement_currency_unconfirmed_or_mismatch")
        self.assertIsNone(self.verify()["winner"])

    def test_declared_order_quantity_needs_pack_proof(self):
        row = self.data["observations"][1]
        del row["units_per_order_item"]
        row.update(order_quantity=2, min_order_quantity=1, checkout_reviewed=True)
        self.assertEqual(self.verify()["outcomes"][1]["status"], "pack_quantity_unconfirmed_or_mismatch")

    def test_new_retail_sources_stay_out_of_rank_until_checkout_scope_is_verified(self):
        path = Path(__file__).resolve().parents[1] / "examples/s80_postnord_alternatives_2026-12-13.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        result = report(data["case"], data["observations"], now=self.clock)
        self.assertEqual(result["offers"], [])
        self.assertIsNone(result["winner"])

    def test_completed_postnord_benchmark_ranks_two_and_rejects_cart_floor(self):
        path = Path(__file__).resolve().parents[1] / "examples/s80_postnord_comparison_2026-12-13.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        day = self.clock.replace(minute=40)
        result = report(data["case"], data["observations"], now=day)
        self.assertEqual(result["status"], "compared")
        self.assertEqual([x["total"] for x in result["offers"]], ["63.00", "88.00"])
        self.assertEqual(result["winner"]["merchant"], "mekanika.se")
        self.assertEqual(result["outcomes"][2]["status"], "basket_below_minimum_goods_total")

    def test_cart_floor_excludes_shipping_and_rejects_malformed_floor(self):
        row = self.data["observations"][0]
        row["minimum_goods_total"] = "25"
        self.assertEqual(self.verify()["outcomes"][0]["status"], "basket_below_minimum_goods_total")
        row["minimum_goods_total"] = "24"
        self.assertEqual(self.verify()["outcomes"][0]["status"], "verified_checkout")
        row["minimum_goods_total"] = None
        self.assertEqual(self.verify()["outcomes"][0]["status"], "basket_minimum_unconfirmed")
