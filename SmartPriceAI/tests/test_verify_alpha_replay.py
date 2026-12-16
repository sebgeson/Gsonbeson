from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from examples import verify_alpha_replay as replay


class VerifyAlphaReplayTests(unittest.TestCase):
    def setUp(self):
        self.examples = Path(__file__).resolve().parents[1] / "examples"

    def test_selftest_has_complete_results_and_does_not_open_network(self):
        output = StringIO()
        with patch("socket.socket", side_effect=AssertionError("unexpected network")), redirect_stdout(output):
            self.assertEqual(replay.main(["--json"]), 0)
        data = json.loads(output.getvalue())
        self.assertEqual((data["status"], data["mode"]), ("pass", "offline_replay"))
        self.assertEqual(data["live_collection"], "not_tested")
        self.assertEqual(data["production_sync"], "not_tested")
        self.assertEqual(len(data["checks"]), 8)
        self.assertTrue(all(c["pass"] for c in data["checks"]))

    def test_fixture_postcodes_and_dates_are_not_taken_from_live_capture(self):
        for name in replay._FIXTURES:
            data = json.loads((self.examples / name).read_bytes())
            with self.subTest(name=name):
                self.assertTrue(name.startswith("synthetic/"))
                if not isinstance(data, list):
                    self.assertEqual(data["capture_method"], "synthetic_fixture")
                    self.assertEqual(data["case"]["postcode"], "12345")
                    data = data["observations"]
                self.assertTrue(all(row["postcode"].replace(" ", "") == "12345"
                                    and row["observed"].startswith("2031-") for row in data))

    def test_normal_windows_line_endings_do_not_change_reference_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "synthetic").mkdir()
            for name in replay._FIXTURES:
                data = (self.examples / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                (folder / name).write_bytes(data)
            self.assertEqual(replay.run(folder)["status"], "pass")
            (folder / name).write_bytes(data + b"\n")
            broken = replay.run(folder)
        self.assertEqual(broken["status"], "fail")
        self.assertEqual(broken["checks"], [{"check": "reference_integrity", "pass": False}])

    def test_a_regression_fails_the_batch_without_masking_other_check_results(self):
        respond = replay._response
        def not_read_only(*args, **kwargs):
            status, headers, body = respond(*args, **kwargs)
            if kwargs.get("method") == "POST":
                status = 200
            return status, headers, body
        with patch.object(replay, "_response", side_effect=not_read_only), redirect_stdout(StringIO()) as out:
            self.assertEqual(replay.main(["--json"]), 1)
        data = json.loads(out.getvalue())
        self.assertEqual([x["check"] for x in data["checks"] if not x["pass"]], ["read_only_api"])
