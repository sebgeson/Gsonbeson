from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from examples.manual_basket import SERVICE
from examples.quote_acceptance import evaluate, fixtures, run_suite


class QuoteAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.basket, self.quote, self.ref = fixtures()
        self.now = datetime(2026, 12, 14, 10, tzinfo=timezone.utc)
        self.allowed = {("demobutik.invalid", SERVICE)}

    def evaluate(self, quote, reference):
        return evaluate(self.basket, quote, reference, allowed_method_pairs=self.allowed, now=self.now)

    def test_correct_complete_quote_is_only_accepted_in_test(self):
        with patch("socket.socket", side_effect=AssertionError("network not allowed")) as network:
            match = self.evaluate(self.quote, self.ref)
            suite = run_suite()
            network.assert_not_called()
        self.assertEqual(match, {"accepted_in_test":True, "rankable":False,
                                 "reason":"matches_independent_reference"})
        self.assertEqual(suite["passed"],len(suite["checks"]))
        self.assertEqual(sum(r["expected"]=="matches_independent_reference" for r in suite["checks"]),1)
        self.assertFalse(suite["merchant_api_tested"])

    def test_rejects_duplicate_casefolded_lines_and_off_by_one_pack(self):
        changed = deepcopy(self.quote)
        changed["items"]["qa-1"] = changed["items"]["QA-1"]
        self.assertEqual(self.evaluate(changed,self.ref)["reason"],"basket_mismatch")
        changed = deepcopy(self.quote)
        changed["items"]["QA-1"]["quantity"] = 1
        self.assertEqual(self.evaluate(changed,self.ref)["reason"],"package_count_mismatch")
        changed = deepcopy(self.quote)
        changed["items"][8] = changed["items"].pop("QA-2")
        self.assertEqual(self.evaluate(changed,self.ref)["reason"],"basket_mismatch")

    def test_pack_shape_must_match_manual_review_even_if_physical_count_matches(self):
        ref = deepcopy(self.ref)
        ref["items"]["qa-1"]["packs"]=2
        ref["items"]["qa-1"]["units_per_pack"]=1
        self.assertEqual(self.evaluate(self.quote,ref)["reason"],"reference_items_differ")

    def test_equal_totals_do_not_mask_wrong_scope_amounts_or_approval(self):
        early = dict(self.ref, observed=(self.now-timedelta(minutes=40)).isoformat())
        self.assertEqual(self.evaluate(self.quote,early)["reason"],"reference_not_contemporaneous")
        ref = dict(self.ref, goods="225", shipping="50")
        self.assertEqual(self.evaluate(self.quote,ref)["reason"],"reference_amounts_differ")
        self.assertEqual(self.evaluate(dict(self.quote, issuer="other.invalid"),self.ref)["reason"],
                         "issuer_not_approved")
        self.assertEqual(self.evaluate(dict(self.quote, shipping="NaN"),self.ref)["reason"],
                         "incomplete_or_inconsistent_costs")

    def test_blocked_quote_stops_before_attempting_to_read_amounts(self):
        body={"issuer":"demobutik.invalid","source":"partner_quote","state":"access_blocked"}
        self.assertEqual(self.evaluate(body,None)["reason"],"access_blocked")
        self.assertEqual(self.evaluate(dict(body, state="final_pre_order_quote"),None)["reason"],
                         "invalid_quote_fields")

    def test_command_reports_only_expected_outcomes_never_quote_or_order_data(self):
        r=subprocess.run([sys.executable,"-B","-m","examples.quote_acceptance","--json"],
                         check=True,capture_output=True,timeout=10)
        report=json.loads(r.stdout)
        self.assertEqual(report["passed"],30)
        self.assertFalse(report["rankable"])
        self.assertEqual(report["network_requests"],0)
        self.assertNotIn("demobutik.invalid",r.stdout.decode())
        self.assertNotIn("12345",r.stdout.decode())
