from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import subprocess
import sys
import unittest

from examples.import_postnord_two_cart_capture import read_capture
from examples.public_catalog_budget import estimate


class PublicCatalogBudgetTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/synthetic/public-catalog-budget.json"
        self.data = json.loads(path.read_bytes())
        self.now = datetime(2031, 12, 14, 2, 31, tzinfo=timezone.utc)

    def test_packs_and_tariff_are_accounted_without_rank_or_verified_checkout(self):
        report = estimate(self.data, now=self.now)
        m, o = report["merchants"]
        self.assertEqual((m["goods"], m["published_shipping"], m["estimate_before_any_extra_fees"]),
                         ("120.00", None, None))
        self.assertEqual((o["goods"], o["published_shipping"], o["estimate_before_any_extra_fees"]),
                         ("103.00", "80.00", "183.00"))
        self.assertFalse(report["rankable"])
        self.assertFalse(report["checkout_verified"])
        self.assertFalse(report["destination_verified"])
        self.assertNotIn("best_options", report)
        with self.assertRaises(ValueError):
            read_capture(report, allow_partial=True)

    def test_freshness_hides_all_amounts_for_expired_or_future_catalog(self):
        for now in (self.now + timedelta(days=1), self.now - timedelta(minutes=2)):
            with self.subTest(now=now):
                report = estimate(self.data, now=now)
                self.assertEqual(report["status"], "not_current")
                for row in report["merchants"]:
                    self.assertIsNone(row["goods"])
                    self.assertIsNone(row["published_shipping"])
                    self.assertIsNone(row["estimate_before_any_extra_fees"])

    def test_checkout_only_shipping_cannot_be_filled_from_an_old_quote(self):
        self.data["merchants"]["mekanika.se"]["shipping"]["amount"] = "39.00"
        with self.assertRaises(ValueError):
            estimate(self.data, now=self.now)

    def test_decoy_pack_session_link_and_wrong_delivery_are_refused(self):
        for key, value in (("pack", 4), ("price", "19.001"),
                           ("url", "https://www.oljemagasinet.se/produkt/osram-original-r5w-2-pack?cart=123")):
            with self.subTest(key=key):
                row = self.data["merchants"]["oljemagasinet.se"]["lines"]["5007"]
                old = row[key]; row[key] = value
                with self.assertRaises(ValueError):
                    estimate(self.data, now=self.now)
                row[key] = old
        self.data["merchants"]["oljemagasinet.se"]["shipping"]["service"] = "PostNord hemleverans"
        with self.assertRaises(ValueError):
            estimate(self.data, now=self.now)

    def test_cli_requires_explicit_file_and_points_to_fictional_example(self):
        command = [sys.executable, "-B", "-m", "examples.public_catalog_budget"]
        root = Path(__file__).resolve().parents[1]
        missing = subprocess.run(command, cwd=root, capture_output=True, timeout=10)
        self.assertEqual(missing.returncode, 2)
        self.assertIn(b"snapshot", missing.stderr)
        help_text = subprocess.run(command + ["--help"], cwd=root, capture_output=True,
                                   timeout=10, check=True).stdout
        example = "examples/synthetic/public-catalog-budget.json"
        self.assertIn(example.encode(), b"".join(help_text.split()))
        result = subprocess.run(command + [example, "--json"], cwd=root, capture_output=True, timeout=10)
        self.assertIn(result.returncode, (0, 2))
        self.assertFalse(json.loads(result.stdout)["rankable"])
