import unittest
from unittest.mock import patch, Mock
from contextlib import redirect_stdout, redirect_stderr
from io import BytesIO, StringIO
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote
import tempfile
import json
from src.cli import main
from src.international_store import HEADERS as INTERNATIONAL_HEADERS
from src.sheets import HEADERS as DOMESTIC_HEADERS

class CLITests(unittest.TestCase):
    def invoke(self,args):
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(args)
        return code,json.loads(out.getvalue()) if out.getvalue() else None
    @patch.dict("os.environ",{"TINYFISH_API_KEY":"secret"},clear=True)
    def test_doctor(self):
        code,data=self.invoke(["doctor"])
        self.assertEqual(code,0)
        self.assertTrue(data["configured"]["TINYFISH_API_KEY"])
        self.assertNotIn("secret",str(data))
    @patch.dict("os.environ", {
        "SMARTPRICE_SPREADSHEET_ID": "configured-sheet",
        "GOOGLE_CLIENT_ID": "test-client",
        "GOOGLE_REFRESH_TOKEN": "test-refresh",
    }, clear=True)
    @patch("providers.http_clients.build_opener")
    @patch("providers.oauth.build_opener")
    def test_doctor_checks_only_header_using_cli_oauth(self, oauth, sheets):
        for target, headers, sheet_range in (
            ("international", INTERNATIONAL_HEADERS, "'International Observations'!A1:V1"),
            ("domestic", DOMESTIC_HEADERS, "Observations!A1:L1"),
        ):
            with self.subTest(target=target):
                oauth.return_value.open.return_value = BytesIO(json.dumps({
                    "access_token": "test-access", "expires_in": 3600,
                }).encode())
                sheets.return_value.open.return_value = BytesIO(
                    json.dumps({"values": [headers]}).encode(),
                )
                code, data = self.invoke(["doctor", "--sheets", target])
                self.assertEqual(code, 0)
                self.assertTrue(data["network_checked"])
                self.assertEqual(data["sheets"], {
                    "target": target, "ok": True, "header_columns": len(headers),
                })
                oauth_request = oauth.return_value.open.call_args.args[0]
                self.assertEqual(oauth_request.full_url, "https://oauth2.googleapis.com/token")
                self.assertEqual(parse_qs(oauth_request.data.decode())["grant_type"], ["refresh_token"])
                sheet_request = sheets.return_value.open.call_args.args[0]
                self.assertEqual(sheet_request.get_method(), "GET")
                self.assertEqual(sheet_request.get_header("Authorization"), "Bearer test-access")
                self.assertEqual(
                    unquote(sheet_request.full_url),
                    f"https://sheets.googleapis.com/v4/spreadsheets/configured-sheet/values/"
                    f"{sheet_range}?valueRenderOption=UNFORMATTED_VALUE",
                )
                self.assertNotIn("test-access", str(data))
                self.assertNotIn("test-refresh", str(data))

        self.assertEqual(oauth.return_value.open.call_count, 2)
        self.assertEqual(sheets.return_value.open.call_count, 2)

    @patch.dict("os.environ", {}, clear=True)
    @patch("providers.oauth.build_opener")
    @patch("providers.http_clients.build_opener")
    def test_doctor_without_configuration_never_uses_network(self, sheets, oauth):
        code, data = self.invoke(["doctor", "--sheets", "international"])
        self.assertEqual(code, 1)
        self.assertFalse(data["network_checked"])
        self.assertEqual(data["sheets"]["stage"], "spreadsheet_configuration")
        with patch.dict("os.environ", {"SMARTPRICE_SPREADSHEET_ID": "configured-sheet"}):
            code, data = self.invoke(["doctor", "--sheets", "international"])
        self.assertEqual(code, 1)
        self.assertFalse(data["network_checked"])
        self.assertEqual(data["sheets"]["stage"], "oauth_configuration")
        oauth.assert_not_called()
        sheets.assert_not_called()

    @patch.dict("os.environ", {
        "SMARTPRICE_SPREADSHEET_ID": "configured-sheet",
        "GOOGLE_CLIENT_ID": "test-client",
        "GOOGLE_REFRESH_TOKEN": "test-refresh",
    }, clear=True)
    @patch("providers.http_clients.build_opener")
    @patch("providers.oauth.build_opener")
    def test_doctor_distinguishes_token_sheet_and_header_failures(self, oauth, sheets):
        oauth.return_value.open.side_effect = HTTPError("", 400, "invalid credentials", None, None)
        code, data = self.invoke(["doctor", "--sheets", "international"])
        self.assertEqual(code, 1)
        self.assertTrue(data["network_checked"])
        self.assertEqual(data["sheets"], {
            "target": "international", "ok": False, "stage": "oauth", "http_status": 400,
        })
        sheets.assert_not_called()

        oauth.return_value.open.side_effect = None
        oauth.return_value.open.return_value = BytesIO(
            b'{"access_token": "test-access", "expires_in": 3600}',
        )
        sheets.return_value.open.side_effect = HTTPError("", 403, "forbidden", None, None)
        code, data = self.invoke(["doctor", "--sheets", "international"])
        self.assertEqual(code, 1)
        self.assertEqual(data["sheets"], {
            "target": "international", "ok": False, "stage": "sheet_read", "http_status": 403,
        })

        oauth.return_value.open.return_value = BytesIO(
            b'{"access_token": "test-access", "expires_in": 3600}',
        )
        sheets.return_value.open.side_effect = None
        sheets.return_value.open.return_value = BytesIO(b'{"values": [["wrong-header"]]}')
        code, data = self.invoke(["doctor", "--sheets", "international"])
        self.assertEqual(code, 1)
        self.assertEqual(data["sheets"], {
            "target": "international", "ok": False, "stage": "header",
        })

    @patch("src.cli.TinyFishClient")
    def test_search(self,fish):
        fish.return_value.search.return_value={"results":[]}
        self.assertEqual(self.invoke(["search","Bosch"]),(0,{"results":[]}))
    @patch.dict("os.environ",{},clear=True)
    def test_missing_destination(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.invoke(["--db",d+"/test.db","queue","status"])[0],1)
    @patch.dict("os.environ",{"SMARTPRICE_SPREADSHEET_ID":"test"},clear=True)
    def test_queue_status(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.invoke(["--db",d+"/test.db","queue","status"]),(0,{"pending":0}))

    @patch("src.cli.Path.home",side_effect=RuntimeError("No home directory"))
    def test_doctor_without_home(self,home):
        self.assertEqual(self.invoke(["doctor"])[0],0)
        home.assert_not_called()
    @patch.dict("os.environ",{"SMARTPRICE_SPREADSHEET_ID":"test"},clear=True)
    @patch("src.cli.Path.home",side_effect=RuntimeError("No home directory"))
    def test_explicit_db_without_home(self,home):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.invoke(["--db",d+"/test.db","queue","status"]),(0,{"pending":0}))
        home.assert_not_called()
