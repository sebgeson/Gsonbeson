from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from examples.purchase_list_view import application


class PurchaseListViewTests(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).resolve().parents[1] / "examples"
        self.files = [folder / "s80-postnord-kassaprov-2026-12-14.json",
                      folder / "s80-postnord-r5w-2026-12-14.json"]
        self.capture = folder / "postnord-two-cart-browser-export-2026-12-14.json"
        self.now = datetime(2026, 12, 14, 1, 53, tzinfo=timezone.utc)

    def serve(self, *, files=None, capture=True, **kw):
        app = application(self.files if files is None else files,
                          reviewed_capture=self.capture if capture else None,
                          clock=lambda: self.now)
        state = []
        response = app({"PATH_INFO": "/api/purchase-plan", "QUERY_STRING": "", "REQUEST_METHOD": "GET"} | kw,
                       lambda status, headers: state.append((status, dict(headers))))
        code, headers = state[0]
        return code, headers, b"".join(response).decode()

    def test_real_carts_render_as_ranked_data(self):
        status, headers, raw = self.serve()
        self.assertEqual(status, "200 OK")
        self.assertEqual(headers["Cache-Control"], "no-store")
        result = json.loads(raw)
        self.assertEqual([o["total"] for o in result["options"]], ["85.00", "107.00", "124.00"])
        self.assertEqual(result["saving_vs_separate_orders"], "39.00")

    def test_view_treats_files_as_dated_not_persistent_live_quotes(self):
        self.now += timedelta(days=2)
        _, _, raw = self.serve()
        result = json.loads(raw)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["best_options"], [])
        self.assertEqual(result["separate_orders"]["missing_articles"], ["7506", "5007"])

    def test_no_reviewed_capture_keeps_separate_orders_distinct(self):
        _, _, raw = self.serve(capture=False)
        result = json.loads(raw)
        self.assertEqual(result["status"], "only_complete_option")
        self.assertEqual(result["best_options"][0]["kind"], "separate_orders")
        self.assertEqual(result["best_options"][0]["total"], "124.00")
        self.assertIsNone(result["saving_vs_separate_orders"])

    def test_missing_article_can_be_read_without_presenting_a_total(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / "missing.json"
            reference = json.loads(self.files[1].read_text(encoding="utf-8"))
            reference["observations"] = []
            p.write_text(json.dumps(reference), encoding="utf-8")
            _, _, raw = self.serve(files=[self.files[0], p], capture=False)
        result = json.loads(raw)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["options"], [])
        self.assertEqual(result["separate_orders"]["verified_subtotal"]["total"], "63.00")
        self.assertEqual(result["separate_orders"]["missing_articles"], ["5007"])

    def test_invalid_files_do_not_leak_path_or_bad_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sensitive-private-filename.json"
            path.write_text("<invalid contents>", encoding="utf-8")
            status, _, raw = self.serve(files=[path])
        self.assertEqual(status, "422 Unprocessable Entity")
        self.assertEqual(json.loads(raw), {"error": "invalid_checkout_evidence"})
        self.assertNotIn(path.name, raw)

    def test_browser_can_only_read_preselected_files(self):
        self.assertEqual(self.serve(PATH_INFO="/etc/passwd")[0], "404 Not Found")
        self.assertEqual(self.serve(REQUEST_METHOD="POST")[0], "405 Method Not Allowed")
        self.assertEqual(self.serve(QUERY_STRING="file=other.json")[0], "400 Bad Request")
        code, headers, html = self.serve(PATH_INFO="/")
        self.assertEqual(code, "200 OK")
        self.assertIn("charset=utf-8", headers["Content-Type"])
        self.assertIn("Inköpslista och samfrakt", html)
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
