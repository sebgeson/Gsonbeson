from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from examples.guided_checkout_review import collect, main, read_manual
from examples.purchase_list_view import application


class GuidedCheckoutReviewTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(__file__).resolve().parents[1] / "examples"
        self.files = [self.base / name for name in (
            "synthetic/article-a.json", "synthetic/article-b.json")]
        self.now = datetime(2031, 12, 14, 1, 53, tzinfo=timezone.utc)
        self.answers = ["1", "2031-12-14T02:50+01:00", "123 45", "2", "2", "ja",
                        "120", "45", "0", "165,00", "ja", "ja"]

    def collect(self, answers=None):
        it = iter(self.answers if answers is None else answers)
        return collect(lambda _:next(it), now=self.now, legacy_postcode="12345")

    def serve(self, manual, browser=None):
        app = application(self.files, manual_captures=manual, reviewed_capture=browser, clock=lambda:self.now, legacy_postcode="12345")
        out = []
        raw = app({"PATH_INFO": "/api/purchase-plan", "REQUEST_METHOD": "GET"},
                  lambda status, headers: out.append(status))
        return out[0], json.loads(b"".join(raw))

    def test_guided_normalization_and_specific_provenance(self):
        data = self.collect()
        self.assertEqual(data["observed"], "2031-12-14T01:50:00+00:00")
        self.assertEqual(data["total"], "165.00")
        self.assertEqual(data["postcode"], "12345")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "manual.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            code, plan = self.serve([path])
        self.assertEqual(code, "200 OK")
        self.assertEqual([o["total"] for o in plan["options"]], ["165.00", "210.00"])
        self.assertEqual(plan["options"][0]["evidence_origin"], "manual_checkout_review")
        self.assertFalse(plan["capture_coverage"]["complete"])
        self.assertEqual(plan["capture_coverage"]["source"], "saved_capture_with_manual_review")

    def test_no_default_review_mismatch_and_old_or_future_times_rejected(self):
        for index, value in ((1, ""), (1, "2031-12-15T02:50+01:00"),
                             (1, "2031-12-12T02:50+01:00"), (2, "00000"),
                             (4, "1"), (5, "nej"), (9, "164.90"), (10, "nej"), (11, "nej"), (11, "")):
            with self.subTest(index=index, value=value):
                answers = self.answers.copy()
                answers[index] = value
                with self.assertRaises(ValueError):
                    self.collect(answers)

    def test_rejects_personal_fields_and_unknown_sources(self):
        for update in ({"customer": "private text"}, {"merchant": "other.invalid"}, {"vat_included": False}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                read_manual(dict(self.collect(), **update), legacy_postcode="12345")

    def test_duplicate_sources_and_expiry_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "manual.json"
            path.write_text(json.dumps(self.collect()), encoding="utf-8")
            code, reply = self.serve([path], self.base / "synthetic/two-cart.json")
            self.assertEqual(code, "422 Unprocessable Entity")
            self.assertEqual(reply, {"error":"invalid_checkout_evidence"})
            self.now += timedelta(days=2)
            code, reply = self.serve([path])
            self.assertEqual(code, "200 OK")
            self.assertEqual(reply["options"], [])
            row = reply["capture_coverage"]["merchants"][0]
            self.assertEqual(row["status"], "stale_or_future")

    def test_aborted_run_does_not_create_file_and_existing_file_is_untouched(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "new.json"
            with patch("examples.guided_checkout_review.collect", side_effect=EOFError), redirect_stdout(
                    StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main([str(path)])
            self.assertFalse(path.exists())
            path.write_text("original", encoding="utf-8")
            with patch("examples.guided_checkout_review.collect", return_value=self.collect()), redirect_stdout(
                    StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main([str(path)])
            self.assertEqual(path.read_text(encoding="utf-8"), "original")
