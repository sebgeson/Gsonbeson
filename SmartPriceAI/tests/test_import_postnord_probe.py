from datetime import datetime, timezone
import json
from pathlib import Path
import unittest

from examples.import_postnord_probe import CASE, SHOPS, import_capture as parse_capture
from src.checkout_validation import report


def import_capture(data, **options):
    shops = {host: (sku, f"https://{host}/demo-produkt/7506", pack,
                    None if point is None else "Fiktivt provombud")
             for host, (sku, _url, pack, point) in SHOPS.items()}
    return parse_capture(data, case=dict(CASE, postcode="12345"), shops=shops, **options)


class PostNordProbeImport(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/synthetic/browser-probe.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))
        self.clock = datetime(2031, 12, 13, 22, 43, tzinfo=timezone.utc)

    def verify(self, reviewed):
        payload = import_capture(self.data, reviewed=reviewed, now=self.clock)
        return report(payload["case"], payload["observations"], now=self.clock)

    def test_confirmed_capture_compares_two_exact_totals(self):
        r = self.verify(True)
        self.assertEqual([o["total"] for o in r["offers"]], ["107.00", "134.00"])
        self.assertEqual(r["winner"]["merchant"], "mekanika.se")
        self.assertEqual(r["offers"][1]["order_quantity"], 1)

    def test_default_does_not_rank_unreviewed_capture(self):
        raw = import_capture(self.data, now=self.clock)
        self.assertEqual(report(raw["case"], raw["observations"], now=self.clock)["offers"], [])
        self.assertIs(raw["capture_context"]["isolated_cold_start_reported"], False)

    def test_shared_profile_fixture_is_not_cold_start_evidence(self):
        with self.assertRaisesRegex(ValueError, "isolated profile"):
            import_capture(self.data, reviewed=True, require_cold_start=True, now=self.clock)

    def test_reviewed_cold_start_requires_strict_metadata(self):
        self.data["browser_profile_isolation_verified"] = True
        with self.assertRaisesRegex(ValueError, "explicitly reviewed"):
            import_capture(self.data, require_cold_start=True, now=self.clock)
        accepted = import_capture(self.data, reviewed=True, require_cold_start=True, now=self.clock)
        self.assertIs(accepted["capture_context"]["isolated_cold_start_reported"], True)
        for field, invalid_values in (
            ("browser_profile_isolation_verified", (None, False, "true", 1)),
            ("started_from_empty_test_carts", (None, False, "true", 1)),
            ("manual_corrections_during_run", (None, False, 1, -1, "0", 0.0)),
        ):
            for value in invalid_values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    import_capture({**self.data, field: value}, reviewed=True,
                                   require_cold_start=True, now=self.clock)

    def test_shared_profile_evidence_can_still_be_ranked_after_review(self):
        raw = import_capture(self.data, reviewed=True, now=self.clock)
        self.assertIs(raw["capture_context"]["browser_profile_isolation_reported"], False)
        self.assertEqual(len(report(raw["case"], raw["observations"], now=self.clock)["offers"]), 2)

    def test_bad_scope_price_or_timestamp_rejected(self):
        baseline = self.data["results"][1].copy()
        for overrides in ({"physical": True}, {"orderQuantity": 2}, {"postcode": "45000"},
                          {"delivery": "PostNord paketbox"}, {"point": None}, {"total": 135},
                          {"total": float("inf")}, {"sku": "7506ULT"}, {"currency": "EUR"},
                          {"observed": "2031-12-13T22:41:59Z"}):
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
