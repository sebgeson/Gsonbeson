from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from examples.import_postnord_probe import import_capture
from src.checkout_validation import report


class PostNordProbeImport(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/s80_postnord_browser_run_2026-12-13.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.clock = datetime(2026, 12, 13, 22, 43, tzinfo=timezone.utc)

    def verify(self, reviewed):
        payload = import_capture(self.data, reviewed=reviewed, now=self.clock)
        return report(payload["case"], payload["observations"], now=self.clock)

    def test_confirmed_capture_compares_two_exact_totals(self):
        r = self.verify(True)
        self.assertEqual([o["total"] for o in r["offers"]], ["63.00", "88.00"])
        self.assertEqual(r["winner"]["merchant"], "mekanika.se")
        self.assertEqual(r["offers"][1]["order_quantity"], 1)

    def test_default_does_not_rank_unreviewed_capture(self):
        raw = import_capture(self.data, now=self.clock)
        self.assertEqual(report(raw["case"], raw["observations"], now=self.clock)["offers"], [])

    def test_bad_scope_price_or_timestamp_rejected(self):
        baseline = self.data["results"][1].copy()
        for overrides in ({"physical": True}, {"orderQuantity": 2}, {"postcode": "45000"},
                          {"delivery": "PostNord paketbox"}, {"point": None}, {"total": 89},
                          {"total": float("inf")}, {"sku": "7506ULT"}, {"currency": "EUR"},
                          {"observed": "2026-12-13T22:41:59Z"}):
            with self.subTest(overrides=overrides):
                self.data["results"][1] = {**baseline, **overrides}
                with self.assertRaises(ValueError):
                    self.verify(True)

    def test_partial_or_duplicate_fetch_cannot_produce_a_comparison(self):
        self.data["results"][1] = self.data["results"][0].copy()
        with self.assertRaises(ValueError):
            self.verify(True)
        self.data["results"].pop()
        with self.assertRaises(ValueError):
            self.verify(True)
