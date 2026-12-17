from copy import deepcopy
from html.parser import HTMLParser
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from examples.quote_acceptance import run_suite
from examples.quote_test_view import application, render
from examples.shopping_workflow import Session


def get(app, path, *, method="GET", query=""):
    calls = []
    response = app({"PATH_INFO":path, "REQUEST_METHOD":method, "QUERY_STRING":query},
                   lambda status, headers: calls.append((status,dict(headers))))
    return (*calls[0], b"".join(response).decode())


class ElementCount(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class QuoteTestViewTests(unittest.TestCase):
    def test_summary_lists_every_case_in_swedish_without_fictional_totals(self):
        parser = ElementCount()
        s, headers, body = get(application(standalone=True), "/offertprov")
        self.assertEqual(s,"200 OK")
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
        self.assertNotIn("script-src",headers["Content-Security-Policy"])
        self.assertIn("30 av 30 prov godkända",body)
        self.assertIn("Avvisades som väntat",body)
        self.assertIn("Matchade referensen i testet",body)
        self.assertIn("Inga riktiga kassapriser",body)
        self.assertIn("Frakten saknas",body)
        self.assertNotIn("270.00",body)
        self.assertNotIn("demobutik.invalid",body)
        self.assertNotIn("Till inköpslistan",body)
        parser.feed(body)
        self.assertEqual([tag for tag,_ in parser.tags].count("li"),30)
        self.assertEqual([tag for tag,_ in parser.tags].count("details"),5)
        self.assertIn(("a",{"href":"/api/offertprov"}),parser.tags)

    def test_a_failed_case_opens_its_group_and_does_not_claim_success(self):
        result = deepcopy(run_suite())
        result["checks"][-1]["pass"] = False
        result["checks"][-1]["observed"] = "<img src=x onerror=alert(1)>"
        body = render(result)
        self.assertIn("29 av 30 prov godkända",body)
        self.assertIn("Oväntat resultat",body)
        self.assertIn("<details open><summary><strong>Oberoende kontroll",body)
        self.assertNotIn("onerror=",body)
        result["checks"].append({"check":"<script>test</script>","observed":"x","pass":False})
        self.assertNotIn("<script>test</script>",render(result))

    def test_json_is_strictly_local_no_input_and_reruns_only_on_read(self):
        runner=Mock(side_effect=run_suite)
        app=application(standalone=True,runner=runner)
        self.assertEqual(get(app,"/api/offertprov",method="POST")[0],"405 Method Not Allowed")
        self.assertEqual(get(app,"/api/offertprov",query="file=other.json")[0],"400 Bad Request")
        self.assertEqual(get(app,"/etc/passwd")[0],"404 Not Found")
        runner.assert_not_called()
        with patch("socket.socket",side_effect=AssertionError("network not allowed")) as network:
            for path in ("/api/offertprov","/offertprov"):
                status,_,data=get(app,path)
                self.assertEqual(status,"200 OK")
                if path.startswith("/api"):
                    doc=json.loads(data)
                    self.assertFalse(doc["rankable"])
                    self.assertFalse(doc["merchant_api_tested"])
                    self.assertEqual(doc["network_requests"],0)
                    self.assertEqual(doc["passed"],30)
            self.assertEqual(runner.call_count,2)
            network.assert_not_called()

    def test_offertprov_is_a_separate_route_and_never_touches_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            session=Session(Path(tmp)/"s")
            session.start({"postcode":"12345","items":{"DEMO-1":{"brand":"Exempel","quantity":1}}})
            app=session.app()
            before=json.loads(get(app,"/api/purchase-plan")[2])
            payloads={p.name:p.read_bytes() for p in session.path.iterdir()}
            self.assertIn('href="/offertprov"',get(app,"/")[2])
            self.assertIn("Till inköpslistan",get(app,"/offertprov")[2])
            self.assertEqual(json.loads(get(app,"/api/offertprov")[2])["passed"],30)
            self.assertEqual({p.name:p.read_bytes() for p in session.path.iterdir()},payloads)
            after=json.loads(get(app,"/api/purchase-plan")[2])
            self.assertEqual(before["options"],after["options"])
            self.assertNotIn("offertprov",after)
            self.assertEqual(after["status"],"incomplete")
