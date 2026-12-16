from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from examples.manual_basket import HOME_SERVICE, SERVICE, search_links
from examples.shopping_workflow import Session, run


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.session = Session(Path(temp.name) / "session")
        self.basket = {"postcode": "12345", "items": {"CX-20": {"brand": "Test & Co", "quantity": 3},
                       "KP-55": {"brand": "Demo B", "quantity": 2}}}
        self.time = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)

    def capture(self, shop, *, minute=0, goods=190):
        return {"merchant": shop, "observed": (self.time+timedelta(minutes=minute)).isoformat(),
                "postcode": self.basket["postcode"], "items": self.basket["items"],
                "currency": "SEK", "delivery": self.basket.get("delivery", SERVICE),
                "vat_included": True, "goods": str(goods), "shipping": "50",
                "fees": "0", "total": str(goods+50)}

    def serve(self, method="GET", path="/api/purchase-plan", query=""):
        app = self.session.app(clock=lambda:self.time+timedelta(minutes=1))
        status = []
        raw = b"".join(app({"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query},
                            lambda code, headers: status.append(code)))
        return status[0], json.loads(raw) if path != "/" else raw.decode()

    def test_links_use_only_exact_brand_sku_and_allowed_shop(self):
        for link in search_links(self.basket):
            url = urlsplit(link["url"])
            self.assertEqual((url.scheme,url.netloc),("https","www.google.com"))
            self.assertNotIn("12345", link["url"])
            self.assertEqual(parse_qs(url.query)["q"], [
                f'site:{link["merchant"]} "{link["brand"]}" "{link["article"]}"'])
        self.assertEqual({x["merchant"] for x in search_links(dict(self.basket, delivery=HOME_SERVICE))},
                         {"ak24.se"})

    def test_single_workflow_creates_searches_reviews_and_reopens_without_network(self):
        answers = iter(("1","12345","2","CX-20","Test & Co","3","KP-55","Demo B","2",
                        "1","2","1",self.time.isoformat(),"12345","3","2","ja","ja",
                        "190","50","0","240","ja","3"))
        output = []
        served = []
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return self.time + timedelta(minutes=1)
        with patch("examples.guided_checkout_review.datetime", Clock), \
             patch("examples.shopping_workflow.webbrowser.open") as browser:
            self.assertEqual(run(self.session, lambda _:next(answers), output.append,
                                 serve=lambda s,no_browser:served.append((s,no_browser)), no_browser=True), 0)
            browser.assert_not_called()
        self.assertEqual(served, [(self.session, True)])
        self.assertTrue(any("https://www.google.com/search?" in s for s in output))
        _, result = self.serve()
        self.assertEqual(result["status"], "only_complete_option")
        self.assertEqual(result["options"][0]["total"], "240.00")
        self.assertEqual(result["options"][0]["evidence_origin"], "manual_checkout_review")
        self.assertEqual(len(result["search_links"]), 4)
        self.assertFalse(result["capture_coverage"]["complete"])
        resumed = iter(("0",))
        self.assertEqual(run(Session(self.session.path), lambda _:next(resumed), output.append), 0)
        self.assertEqual(len(list(self.session.path.glob("*.json"))), 2)
        with self.assertRaises(FileExistsError):
            self.session.start(self.basket)

    def test_invalid_list_fields_can_be_retried_without_retyping_rows(self):
        values = ("9", "1", "12", "123 45", "0", "2",
                  "?", "DEMO-A17", "", "Provmarke", "0", "2",
                  "demo-a17", "DEMO-B42", "Provmarke", "", "3", "0")
        completed = subprocess.run(
            [sys.executable, "-B", "-m", "examples.shopping_workflow",
             str(self.session.path), "--no-browser"],
            input="\n".join(values) + "\n", encoding="utf-8", capture_output=True,
            env={**os.environ, "PYTHONUTF8": "1"}, timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        for text in ("Välj 1 eller 2.", "fem siffror", "mellan 1 och 50 artiklar",
                     "Ogiltigt artikelnummer.", "Ogiltigt märke.", "Dubblerat artikelnummer.",
                     "Ogiltigt fysiskt antal."):
            self.assertIn(text, completed.stdout)
        self.assertEqual(completed.stdout.count("Exakt artikelnummer 1:"), 2)
        self.assertEqual(completed.stdout.count("Exakt artikelnummer 2:"), 2)
        self.assertEqual(self.session.read(), {
            "postcode": "12345",
            "items": {"demo-a17": {"brand": "Provmarke", "quantity": 2},
                      "demo-b42": {"brand": "Provmarke", "quantity": 3}},
        })

    def test_cancel_during_a_retry_does_not_save_a_partial_list(self):
        answers = iter(("1", "12345", "2", "DEMO-A17", "Provmarke", "2",
                        "DEMO-B42", "Provmarke", ""))
        output = []

        def ask(_):
            try:
                return next(answers)
            except StopIteration:
                raise EOFError from None

        with self.assertRaises(EOFError):
            run(self.session, ask, output.append)
        self.assertIn("Ogiltigt fysiskt antal.", output)
        self.assertFalse(self.session.basket_path.exists())

    def test_newest_saved_checkout_ranks_and_an_invalid_other_shop_is_isolated(self):
        self.session.start(self.basket)
        self.session.save_review(self.capture("mekanika.se", minute=-30, goods=50), self.basket)
        self.session.save_review(self.capture("mekanika.se", minute=-10, goods=200), self.basket)
        self.session.save_review(self.capture("oljemagasinet.se", minute=-5, goods=180), self.basket)
        _, result = self.serve()
        self.assertEqual(result["status"], "compared")
        self.assertEqual([o["total"] for o in result["options"]], ["230.00","250.00"])
        self.assertTrue(result["capture_coverage"]["complete"])
        (self.session.path/"review-oljemagasinet.se-malformed.json").write_text("{}", encoding="utf-8")
        _, partial = self.serve()
        self.assertEqual([o["total"] for o in partial["options"]], ["250.00"])
        self.assertFalse(partial["capture_coverage"]["complete"])
        self.assertEqual(partial["capture_coverage"]["merchants"][1]["status"],"invalid_manual_capture")

    def test_keeps_only_latest_and_refuses_future_old_or_conflicting_capture(self):
        self.session.start(self.basket)
        self.session.save_review(self.capture("mekanika.se", minute=-8), self.basket)
        self.session.save_review(self.capture("mekanika.se", minute=30), self.basket)
        self.session.save_review(self.capture("oljemagasinet.se", minute=-2000), self.basket)
        _, result = self.serve()
        self.assertEqual(result["options"], [])
        self.assertEqual([m["status"] for m in result["capture_coverage"]["merchants"]],
                         ["stale_or_future","stale_or_future"])
        self.session.save_review(self.capture("mekanika.se", minute=30, goods=191), self.basket)
        self.assertEqual(self.serve()[1]["capture_coverage"]["merchants"][0]["status"],
                         "conflicting_manual_captures")

    def test_home_workflow_has_single_store_and_http_cannot_change_files(self):
        self.basket["delivery"] = HOME_SERVICE
        self.session.start(self.basket)
        self.session.save_review(self.capture("ak24.se"), self.basket)
        files = {f.name:f.read_bytes() for f in self.session.path.glob("*.json")}
        self.assertEqual(self.serve(method="POST")[0], "405 Method Not Allowed")
        self.assertEqual(self.serve(query="file=other.json")[0], "400 Bad Request")
        code, result = self.serve()
        self.assertEqual(code,"200 OK")
        self.assertEqual(result["status"],"only_complete_option")
        self.assertEqual(result["delivery_method"],HOME_SERVICE)
        self.assertEqual(len(result["search_links"]),2)
        self.assertTrue(result["capture_coverage"]["complete"])
        self.assertEqual({f.name:f.read_bytes() for f in self.session.path.glob("*.json")}, files)
        self.assertIn("Söklänkar för artiklarna", self.serve(path="/")[1])

    def test_command_line_resumes_and_prints_links(self):
        self.session.start(self.basket)
        r = subprocess.run([sys.executable, "-B", "-m", "examples.shopping_workflow",
                           str(self.session.path), "--links-json"], capture_output=True, check=True)
        self.assertEqual(json.loads(r.stdout), search_links(self.basket))
