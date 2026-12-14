from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import unittest

from src.combined_checkout import ReviewedCart, compare_checkout_options


class CombinedCheckoutTests(unittest.TestCase):
    def setUp(self):
        directory = Path(__file__).resolve().parents[1] / "examples"
        self.documents = [json.loads((directory / name).read_text(encoding="utf-8")) for name in (
            "s80-postnord-kassaprov-2026-12-14.json", "s80-postnord-r5w-2026-12-14.json")]
        self.clock = datetime(2026, 12, 14, 1, 47, tzinfo=timezone.utc)
        self.m = ReviewedCart("https://www.mekanika.se/kassa", "2026-12-14T01:45:47.504Z",
                              "455 30", "PostNord bemannat ombud", "SEK", "7506=2,5007=2",
                              "46", "39", "0", "85")
        self.o = ReviewedCart("https://www.oljemagasinet.se/kassa", "2026-12-14T01:46:19.323Z",
                              "45530", "PostNord bemannat ombud", "SEK", "5007=2,7506=2",
                              "38", "69", "0", "107")

    def decide(self, *carts, now=None):
        return compare_checkout_options(self.documents, carts, now=now or self.clock)

    def test_real_baskets_rank_85_107_then_separate_124(self):
        result = self.decide(self.o, self.m)
        self.assertEqual(result["status"], "compared")
        self.assertEqual([o["total"] for o in result["options"]], ["85.00", "107.00", "124.00"])
        self.assertEqual(result["best_options"][0]["merchant"], "mekanika.se")
        self.assertEqual(result["saving_vs_separate_orders"], "39.00")
        self.assertEqual(result["gap_to_next_option"], "22.00")

    def test_mismatch_and_unreviewable_candidates_do_not_win(self):
        variants = [
            (dict(items="7506=1,5007=2"), "basket_mismatch"),
            (dict(items="7506=2,9999=2"), "basket_mismatch"),
            (dict(items="7506=2,5007=2,7506=2"), "invalid_cart_items"),
            (dict(postcode="45000"), "delivery_scope_mismatch"),
            (dict(delivery_method="PostNord hemleverans"), "delivery_scope_mismatch"),
            (dict(currency="NOK"), "delivery_scope_mismatch"),
            (dict(source_url="https://www.mekanika.se/kassa?session=hidden"), "unapproved_source"),
            (dict(source_url="https://not-approved.invalid/kassa"), "unapproved_source"),
            (dict(total="84"), "subtotal_does_not_match_checkout"),
            (dict(fees=""), "price_shipping_or_fees_unconfirmed"),
            (dict(shipping="39.001"), "price_shipping_or_fees_unconfirmed"),
            (dict(observed="2026-12-14T02:00:00Z"), "stale_or_future"),
            (dict(observed="2026-12-12T01:45:00Z"), "stale_or_future"),
            (dict(observed="2026-12-14T01:45:00"), "timestamp_unconfirmed"),
        ]
        for change, reason in variants:
            with self.subTest(change=change):
                result = self.decide(replace(self.m, **change), self.o)
                self.assertEqual(result["best_options"][0]["merchant"], "oljemagasinet.se")
                self.assertEqual(result["excluded_combined_carts"][0]["reason"], reason)
                self.assertNotIn("hidden", json.dumps(result))

    def test_conflicting_quotes_for_same_merchant_are_not_ranked(self):
        result = self.decide(self.m, replace(self.m, shipping="40", total="86"), self.o)
        self.assertEqual([o["total"] for o in result["options"]], ["107.00", "124.00"])
        self.assertEqual(result["excluded_combined_carts"],
                         [{"merchant": "mekanika.se", "reason": "duplicate_combined_quote"}])

    def test_higher_combined_total_or_tie_does_not_claim_a_saving(self):
        higher = self.decide(replace(self.m, shipping="80", total="126"))
        self.assertEqual(higher["best_options"][0]["kind"], "separate_orders")
        self.assertIsNone(higher["saving_vs_separate_orders"])
        tied = self.decide(replace(self.m, shipping="78", total="124"))
        self.assertEqual(tied["status"], "tie")
        self.assertEqual(len(tied["best_options"]), 2)
        self.assertIsNone(tied["saving_vs_separate_orders"])

    def test_valid_combined_quote_can_cover_an_incomplete_separate_plan(self):
        self.documents[1]["observations"] = []
        result = self.decide(self.m)
        self.assertEqual(result["status"], "only_complete_option")
        self.assertEqual(result["best_options"][0]["total"], "85.00")
        self.assertIsNone(result["separate_orders"]["total"])
        self.assertIsNone(result["saving_vs_separate_orders"])

    def test_stale_combined_and_separate_quotes_yield_no_winner(self):
        state = self.decide(self.m, self.o, now=self.clock + timedelta(days=2))
        self.assertEqual(state["status"], "incomplete")
        self.assertEqual(state["options"], [])
        self.assertEqual(state["best_options"], [])
        self.assertIsNone(state["saving_vs_separate_orders"])

    def test_merchant_must_be_approved_for_every_article(self):
        self.documents = deepcopy(self.documents)
        self.documents[1]["case"]["approved_hosts"] = ["oljemagasinet.se"]
        result = self.decide(self.m, self.o)
        self.assertEqual(result["excluded_combined_carts"][0]["reason"], "unapproved_source")
        self.assertEqual(result["best_options"][0]["merchant"], "oljemagasinet.se")
