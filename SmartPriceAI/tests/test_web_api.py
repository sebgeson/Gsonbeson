import json
import unittest
from src.web_api import create_app

class WebApiTests(unittest.TestCase):
    def test_api(self):
        app=create_app(lambda:[dict(product_id="ABC",verified=True,identity_match={"matched":True},total="10",currency="SEK",secret="hidden")])
        def request(path="/api/offers",query="",method="GET"):
            status=[]
            body=b"".join(app(dict(PATH_INFO=path,QUERY_STRING=query,REQUEST_METHOD=method),lambda s,h:status.append(s)))
            return status[0],json.loads(body)
        status,body=request(query="q=abc")
        self.assertEqual(status,"200 OK")
        self.assertEqual(len(body["offers"]),1)
        self.assertNotIn("secret",body["offers"][0])
        self.assertEqual(request(query="currency=bad")[0],"400 Bad Request")
        self.assertEqual(request(method="POST")[0],"405 Method Not Allowed")
        self.assertEqual(request(path="/missing")[0],"404 Not Found")
