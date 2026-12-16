"""Loopback test of HTTP OAuth, Sheets and the durable queue; no remote sheet writes."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import tempfile
from threading import Thread
import unittest
from urllib.parse import parse_qs, unquote, urlsplit

from providers.http_clients import APIError, SheetsClient, request_json
from providers.oauth import RefreshTokenProvider
from src.outbox import Outbox
from src.sheets import HEADERS


class StandaloneSheetsSmoke(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db_path = Path(temp.name) / "scratch.db"
        self.row = ["2026-12-13T23:01:00+00:00", "synthetic-retailer", "0007506",
                    "12.00", "SEK", "39.00", "0.00", True, True, True,
                    "https://example.invalid/synthetic", "pickup_point"]
        self.remote = [list(HEADERS)]
        self.state = {"oauth_requests": 0, "append_requests": 0, "failure": None}
        self.clock = 100
        fixture = self

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, status, payload):
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/oauth/token":
                    assert body == {"client_id": "test-client", "refresh_token": "test-refresh",
                                    "grant_type": "refresh_token"}
                    fixture.state["oauth_requests"] += 1
                    return self.reply(200, {"access_token": "fixture-oauth", "expires_in": 600,
                                            "token_type": "Bearer"})
                parsed = urlsplit(self.path)
                assert unquote(parsed.path) == "/v4/spreadsheets/scratch-sheet/values/Observations!A:L:append"
                assert parse_qs(parsed.query) == {"valueInputOption": ["RAW"], "insertDataOption": ["INSERT_ROWS"]}
                assert self.headers["Authorization"] == "Bearer fixture-oauth"
                fixture.state["append_requests"] += 1
                fixture.remote.extend(body["values"])
                if fixture.state["failure"] == "lost_success_response":
                    return self.reply(503, {})
                if fixture.state["failure"] == "duplicate_after_append":
                    fixture.remote.extend(body["values"])
                return self.reply(200, {"updates": {"updatedRows": len(body["values"])}})

            def do_GET(self):
                parsed = urlsplit(self.path)
                assert unquote(parsed.path) == "/v4/spreadsheets/scratch-sheet/values/Observations!A:L"
                assert parse_qs(parsed.query) == {"valueRenderOption": ["UNFORMATTED_VALUE"]}
                assert self.headers["Authorization"] == "Bearer fixture-oauth"
                if fixture.state["failure"] == "read_denied":
                    return self.reply(401, {})
                return self.reply(200, {"values": fixture.remote})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .025}, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def open_clients(self):
        db = sqlite3.connect(self.db_path)
        self.addCleanup(db.close)
        queue = Outbox(db, "scratch-sheet", clock=lambda: self.clock)

        def transport(method, upstream, headers, body):
            port = urlsplit(upstream)
            self.assertEqual(port.netloc, "sheets.googleapis.com")
            return request_json(method, self.origin + port.path + "?" + port.query,
                                headers, body, timeout=3)

        auth = RefreshTokenProvider("test-client", "test-refresh",
                                    exchange_token=lambda fields: request_json(
                                        "POST", self.origin + "/oauth/token", {}, fields, timeout=3))
        return db, queue, SheetsClient("scratch-sheet", auth, transport=transport)

    def cycle(self):
        db, queue, client = self.open_clients()
        with db:
            queue.enqueue(self.row)
        return db, queue.drain(client.read_rows, client.append_raw)

    def test_exactly_one_row_on_two_independent_client_runs(self):
        self.assertEqual(self.cycle()[1], 1)
        self.assertEqual(self.cycle()[1], 0)
        self.assertEqual(self.state["append_requests"], 1)
        self.assertEqual(self.remote[1:], [self.row])
        self.assertEqual(self.state["oauth_requests"], 1)

    def test_http_failure_after_append_is_reconciled_without_second_write(self):
        self.state["failure"] = "lost_success_response"
        with self.assertRaises(APIError) as err:
            self.cycle()
        self.assertEqual(err.exception.status, 503)
        self.clock += 5
        self.state["failure"] = None
        db, exported = self.cycle()
        self.assertEqual(exported, 0)
        self.assertEqual(self.remote[1:], [self.row])
        self.assertEqual(self.state["append_requests"], 1)
        self.assertEqual(db.execute("SELECT done FROM export_queue").fetchone()[0], 1)

    def test_denied_sheet_read_sends_no_append(self):
        self.state["failure"] = "read_denied"
        with self.assertRaises(APIError) as err:
            self.cycle()
        self.assertEqual(err.exception.status, 401)
        self.assertEqual(self.state["append_requests"], 0)

    def test_duplicate_readback_is_not_reported_as_success(self):
        self.state["failure"] = "duplicate_after_append"
        with self.assertRaisesRegex(RuntimeError, "readback mismatch"):
            self.cycle()
        self.state["failure"] = None
        self.clock += 5
        with self.assertRaisesRegex(RuntimeError, "Duplicate observation"):
            self.cycle()
        self.assertEqual(self.state["append_requests"], 1)
        self.assertEqual(len(self.remote[1:]), 2)
