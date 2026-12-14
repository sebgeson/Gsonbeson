from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from examples.import_postnord_two_cart_capture import capture_report, main, read_capture, read_carts
from src.combined_checkout import compare_checkout_options


class PostNordTwoCartCaptureTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(__file__).resolve().parents[1] / "examples"
        self.path = self.base / "postnord-two-cart-browser-export-2026-12-14.json"
        self.docs_paths = [
            self.base / "s80-postnord-kassaprov-2026-12-14.json",
            self.base / "s80-postnord-r5w-2026-12-14.json",
        ]
        self.raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.docs = [json.loads(p.read_text(encoding="utf-8")) for p in self.docs_paths]

    def test_extracts_the_real_checkout_amounts_and_pack_sizes(self):
        carts = read_carts(self.raw)
        self.assertEqual([(c.items, c.goods, c.shipping, c.total) for c in carts],
                         [("5007=2,7506=2", "46.00", "39.00", "85.00"),
                          ("5007=2,7506=2", "38.00", "69.00", "107.00")])
        r = compare_checkout_options(self.docs, carts, now=datetime(2026, 12, 14, 1, 53, tzinfo=timezone.utc))
        self.assertEqual([o["total"] for o in r["options"]], ["85.00", "107.00", "124.00"])

    def test_preview_has_no_ranked_result_and_requires_review(self):
        text = StringIO()
        with redirect_stdout(text):
            status = main([str(self.path), *(str(p) for p in self.docs_paths)])
        reply = json.loads(text.getvalue())
        self.assertEqual(status, 2)
        self.assertEqual(reply["status"], "needs_review")
        self.assertNotIn("best_options", reply)

    def test_extra_or_missing_checkout_data_is_not_imported(self):
        for change in (
            lambda a: a.pop(),
            lambda a: a.__setitem__(1, deepcopy(a[0])),
            lambda a: a[1].__setitem__("session", "not needed"),
            lambda a: a[1].pop("goods"),
            lambda a: a[1].__setitem__("url", "https://www.oljemagasinet.se/kassa?session=ignored"),
            lambda a: a[0].__setitem__("lines", a[0]["lines"] + [a[0]["lines"][0]]),
        ):
            with self.subTest(change=change):
                raw = deepcopy(self.raw)
                change(raw)
                with self.assertRaises(ValueError):
                    read_carts(raw)

    def test_wrong_delivery_total_or_pack_is_not_imported(self):
        for index, key, value in (
            (0, "shipping", "38 kr"),
            (1, "total", "108 kr"),
            (0, "postcode", "450 00"),
            (1, "delivery", "PostNord MyPack Home"),
            (0, "goods", "46 NOK"),
            (0, "lines", [self.raw[0]["lines"][0].replace("2 12 kr", "1 12 kr"), self.raw[0]["lines"][1]]),
            (1, "lines", [self.raw[1]["lines"][0].replace("2-pack", "10-pack"), *self.raw[1]["lines"][1:]]),
            (1, "lines", [self.raw[1]["lines"][0], '- spinbutton "Kvantitet": "2"', *self.raw[1]["lines"][2:]]),
        ):
            with self.subTest(index=index, key=key, value=value):
                raw = deepcopy(self.raw)
                raw[index][key] = value
                with self.assertRaises(ValueError):
                    read_carts(raw)

    def test_partial_capture_labels_each_shop_and_never_completes_the_gate(self):
        raw = [self.raw[0], {"url": self.raw[1]["url"], "failure": "shipping_unconfirmed"}]
        carts, reasons = read_capture(raw, allow_partial=True)
        self.assertEqual(len(carts), 1)
        now = datetime(2026, 12, 14, 1, 53, tzinfo=timezone.utc)
        matched = compare_checkout_options(self.docs, carts, now=now)
        report = capture_report(matched, reasons)
        self.assertEqual([o["total"] for o in matched["options"]], ["85.00", "124.00"])
        self.assertEqual(report, {"source": "saved_capture", "complete": False, "merchants": [
            {"merchant": "mekanika.se", "status": "verified"},
            {"merchant": "oljemagasinet.se", "status": "shipping_unconfirmed"},
        ]})
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "partial.json"
            file.write_text(json.dumps(raw), encoding="utf-8")
            output = StringIO()
            args = [str(file), *(str(p) for p in self.docs_paths), "--reviewed"]
            with redirect_stdout(output), patch(
                "examples.import_postnord_two_cart_capture.compare_checkout_options", return_value=matched
            ):
                self.assertEqual(main(args + ["--allow-partial"]), 2)
            self.assertEqual(json.loads(output.getvalue())["capture_coverage"], report)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as strict:
                main(args)
            self.assertEqual(strict.exception.code, 1)

    def test_empty_capture_reports_missing_for_both_without_fabricated_quote(self):
        carts, reasons = read_capture([], allow_partial=True)
        self.assertFalse(carts)
        self.assertEqual(reasons, {"mekanika.se": "capture_missing",
                                   "oljemagasinet.se": "capture_missing"})

    def test_partial_mode_refuses_untrusted_failure_details_or_duplicate_source(self):
        for raw in (
            [{"url": self.raw[1]["url"], "failure": "checkout_unavailable", "detail": "private text"}],
            [{"url": self.raw[1]["url"], "failure": "some untrusted text"}],
            [self.raw[0], {"url": self.raw[0]["url"], "failure": "checkout_unavailable"}],
            [{"url": self.raw[1]["url"] + "?session=ignored", "failure": "capture_timeout"}],
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                read_capture(raw, allow_partial=True)

    def test_expired_capture_never_becomes_a_recommendation(self):
        r = compare_checkout_options(self.docs, read_carts(self.raw),
                                     now=datetime(2026, 12, 16, 1, 53, tzinfo=timezone.utc))
        self.assertEqual(r["status"], "incomplete")
        self.assertEqual(r["best_options"], [])
        self.assertEqual({x["reason"] for x in r["excluded_combined_carts"]}, {"stale_or_future"})
