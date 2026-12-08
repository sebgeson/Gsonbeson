import csv
import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from src.cli import main
from src.currency import Rate
from src.international_pipeline import run_international
from src.international_store import HEADERS


class InternationalPipelineTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 8)
        self.url = "https://a.example/product"
        self.other_url = "https://b.example/product"
        self.fish = Mock()
        self.fish.fetch.return_value = {
            "results": [{"url": url, "text": "product"} for url in (self.url, self.other_url)],
        }
        self.rates = Mock(return_value={"EUR": Rate("EUR", Decimal(11), self.day, "fixture")})

    def quote(self, **changes):
        charge = {"amount": "10", "currency": "EUR", "vat_included": True}
        zero = {**charge, "amount": "0"}
        return {
            "product_id": "x", "retailer": "A", "dispatch_country": "DE",
            "destination": "SE", "delivery_method": "home", "source": self.url,
            "observed_on": self.day.isoformat(), "product": charge, "shipping": charge,
            "fees": zero, "import_charges": zero, "deliverable": True,
            "tax_verified": True, "import_verified": True, "in_stock": True,
            "compatible": True, **changes,
        }

    def compare(self, rows, **kwargs):
        urls = kwargs.pop("urls", [self.url])
        return run_international(
            self.fish, urls, "x", "SE", "home", rows,
            rates_loader=self.rates, as_of=self.day, **kwargs,
        )

    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "export.csv"
            result = self.compare([self.quote()], export_path=path)
            self.assertEqual(result["ranking"][0][1], Decimal(220))
            with path.open(encoding="utf-8", newline="") as file:
                saved = list(csv.DictReader(file))[0]
            self.assertEqual(json.loads(saved["quote_json"])["shipping"]["currency"], "EUR")
            self.assertEqual(saved["destination"], "SE")

    def test_blocked_source_does_not_require_rates(self):
        self.fish.fetch.return_value["errors"] = [{"url": self.url}]
        result = self.compare([self.quote()])
        self.assertFalse(result["ranking"])
        self.assertEqual(result["unconfirmed_sources"], [self.url])
        self.rates.assert_not_called()

    def test_uses_latest_quote_and_collapses_duplicates(self):
        older = self.quote(
            observed_on=(self.day - timedelta(days=1)).isoformat(),
            product={"amount": "1", "currency": "EUR", "vat_included": True},
        )
        latest = self.quote()
        result = self.compare([older, latest, dict(latest)])
        self.assertEqual(len(result["quotes"]), 1)
        self.assertEqual(result["ranking"][0][1], Decimal(220))
        self.assertEqual(result["evidence_issues"], [])

    def test_rejects_numeric_eligibility_before_deduplication(self):
        valid = self.quote()
        for field in ("deliverable", "tax_verified", "import_verified", "in_stock", "compatible"):
            invalid = self.quote(**{field: 1})
            for invalid_row in (1, 2):
                with self.subTest(field=field, invalid_row=invalid_row):
                    rows = [valid]
                    rows.insert(invalid_row - 1, invalid)
                    result = self.compare(rows)
                    self.assertEqual(len(result["quotes"]), 1)
                    self.assertIs(result["quotes"][0][field], True)
                    self.assertEqual(result["ranking"][0][1], Decimal(220))
                    self.assertEqual(result["evidence_issues"], [
                        {"row": invalid_row, "source": self.url, "reason": "invalid_quote"},
                    ])

    def test_conflict_does_not_fall_back_to_older_quote(self):
        older = self.quote(observed_on=(self.day - timedelta(days=1)).isoformat())
        conflict = self.quote(in_stock=False)
        other = self.quote(source=self.other_url, retailer="B")
        result = self.compare([older, self.quote(), conflict, other], urls=[self.url, self.other_url])
        self.assertEqual([offer.retailer for offer, _, _ in result["ranking"]], ["B"])
        self.assertEqual(result["unconfirmed_sources"], [self.url])
        self.assertEqual(result["evidence_issues"], [
            {"row": 2, "source": self.url, "reason": "conflicting_quotes"},
            {"row": 3, "source": self.url, "reason": "conflicting_quotes"},
        ])

    def test_reports_bad_rows_and_keeps_independent_source(self):
        extra = "https://extra.example/product"
        self.fish.fetch.return_value["results"].append({"url": extra, "text": "product"})
        rows = [
            self.quote(product={"amount": "NaN", "currency": "EUR", "vat_included": True}),
            self.quote(source=extra),
            self.quote(destination="NO"),
            self.quote(observed_on=(self.day + timedelta(days=1)).isoformat()),
            self.quote(source=self.other_url, retailer="B"),
        ]
        result = self.compare(rows, urls=[self.url, self.other_url])
        self.assertEqual([quote["retailer"] for quote in result["quotes"]], ["B"])
        self.assertEqual(result["unconfirmed_sources"], [self.url])
        self.assertEqual(
            [(issue["row"], issue["reason"]) for issue in result["evidence_issues"]],
            [(1, "invalid_quote"), (2, "unexpected_source"), (3, "different_scope"), (4, "future_quote")],
        )

    def test_rejects_non_array_before_fetch(self):
        with self.assertRaises(ValueError):
            self.compare({"quotes": [self.quote()]})
        self.fish.fetch.assert_not_called()

    def test_cli_exports_only_selected_evidence_and_replay_is_idempotent(self):
        sheet = [list(HEADERS)]
        remote = Mock()
        remote.read_rows.side_effect = lambda: sheet
        remote.append_raw.side_effect = sheet.extend
        feed = f'<root><day time="{self.day}"><rate currency="SEK" rate="11"/></day></root>'
        rows = [
            self.quote(),
            self.quote(in_stock=False),
            self.quote(source=self.other_url, retailer="B"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            evidence = base / "quotes.json"
            evidence.write_text(json.dumps(rows), encoding="utf-8")
            database = base / "history.db"
            args = [
                "--db", str(database), "international", "x", self.url, self.other_url,
                "--evidence", str(evidence), "--destination", "SE", "--export",
            ]
            with (
                patch.dict("os.environ", {"SMARTPRICE_SPREADSHEET_ID": "fixture"}),
                patch("src.cli.TinyFishClient", return_value=self.fish),
                patch("src.cli.RefreshTokenProvider.from_env"),
                patch("providers.http_clients.InternationalSheetsClient", return_value=remote),
                patch("providers.ecb.urlopen", side_effect=lambda *args, **kwargs: io.BytesIO(feed.encode())),
                patch("src.international_pipeline.date") as clock,
            ):
                clock.today.return_value = self.day
                clock.fromisoformat.side_effect = date.fromisoformat
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main([*args, "--csv", str(base / "export.csv")]), 0)
                first = json.loads(output.getvalue())
                self.assertEqual(first["exported"], 1)
                self.assertEqual(first["ranking"][0][0]["retailer"], "B")
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(output.getvalue())["exported"], 0)
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM international_observations").fetchone(), (1,))
                self.assertEqual(db.execute("SELECT done FROM international_export_queue").fetchall(), [(1,)])
            self.assertEqual(len(sheet), 2)
            self.assertEqual(sheet[1][3], "B")
            remote.append_raw.assert_called_once()
