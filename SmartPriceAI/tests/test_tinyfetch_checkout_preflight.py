from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
import io
import json
from pathlib import Path
import tempfile
import unittest

from examples.import_postnord_two_cart_capture import read_capture, capture_report
from examples.tinyfetch_checkout_preflight import main, summarize, _PRODUCTS, _CHECKOUTS
from src.combined_checkout import compare_checkout_options


class TinyFetchCheckoutPreflightTests(unittest.TestCase):
    def setUp(self):
        self.mek, self.olje = _CHECKOUTS
        product = next(iter(_PRODUCTS))
        self.raw = {
            "results": [
                {"url": product, "final_url": product, "text": "GL-7506\n12 kr"},
                {"url": self.mek, "final_url": self.mek, "text": "Varukorgen är tom.\ncontact@example.invalid"},
            ],
            "errors": [{"url": self.olje, "error": "bot_blocked"}],
        }

    def test_empty_and_blocked_are_different_and_not_quotes(self):
        report = summarize(self.raw)
        self.assertEqual(report["verified_checkouts"], 0)
        self.assertFalse(report["can_rank"])
        self.assertEqual([x["status"] for x in report["checkouts"]], ["empty_cart", "access_blocked"])
        self.assertEqual(report["products"][0]["status"], "public_product_found")
        self.assertNotIn("contact@example.invalid", json.dumps(report))
        carts, reasons = read_capture(report["failure_markers"], allow_partial=True)
        self.assertEqual(carts, [])
        self.assertEqual(reasons, {"mekanika.se":"empty_cart", "oljemagasinet.se":"access_blocked"})

        base = Path(__file__).resolve().parents[1] / "examples"
        docs = [json.loads((base / name).read_bytes()) for name in (
            "s80-postnord-kassaprov-2026-12-14.json", "s80-postnord-r5w-2026-12-14.json")]
        options = compare_checkout_options(docs, carts, now=datetime.fromisoformat("2026-12-14T01:53:00+00:00"))
        self.assertEqual([row["kind"] for row in options["options"]], ["separate_orders"])
        self.assertIsNone(options["saving_vs_separate_orders"])
        self.assertFalse(capture_report(options, reasons)["complete"])

    def test_cart_text_with_apparent_total_still_cannot_verify_shipping(self):
        self.raw["results"][1]["text"] = "PostNord Service Point\n45530\nTotalt 85 kr"
        self.assertEqual(summarize(self.raw)["checkouts"][0]["status"], "checkout_unconfirmed")
        self.raw["results"][1]["final_url"] = self.mek + "?session=never-export"
        report = summarize(self.raw)
        self.assertEqual(report["checkouts"][0]["status"], "checkout_unavailable")
        self.assertNotIn("never-export", json.dumps(report))

    def test_rejects_duplicate_and_unapproved_result_rows(self):
        self.raw["errors"].append({"url": self.mek, "error": "timeout"})
        with self.assertRaises(ValueError):
            summarize(self.raw)
        self.raw["errors"][-1]["url"] = "https://example.invalid/"
        with self.assertRaises(ValueError):
            summarize(self.raw)

    def test_cli_partial_result_returns_two_and_malformed_file_returns_one(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "probe.json"
            p.write_text(json.dumps(self.raw), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main([str(p), "--failure-markers"]), 2)
            self.assertEqual(len(json.loads(output.getvalue())), 2)
            p.write_text("invalid", encoding="utf-8")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                main([str(p)])
            self.assertEqual(exc.exception.code, 1)
