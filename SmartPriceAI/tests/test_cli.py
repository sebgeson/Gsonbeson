import unittest
from unittest.mock import patch, Mock
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import tempfile
import json
from src.cli import main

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
