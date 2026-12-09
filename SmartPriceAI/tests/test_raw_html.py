import unittest
from email.message import Message
from src.raw_html import read_html
from src.live_offers import tinyfish_fetch

class Response:
    def __init__(self,text,kind):
        self.text=text.encode()
        self.headers=Message()
        self.headers["Content-Type"]=kind
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def read(self,n): return self.text[:n]

class Opener:
    def __init__(self,deny=False): self.deny=deny
    def open(self,req,timeout):
        if req.full_url.endswith("/robots.txt"):
            return Response("User-agent: *\nDisallow: /" if self.deny else "User-agent: *\nDisallow:","text/plain")
        return Response("<html>test</html>","text/html")

class RawTests(unittest.TestCase):
    def test_reader(self):
        self.assertEqual(read_html("https://example.org/p",allowed_hosts=["example.org"],opener=Opener()),"<html>test</html>")
        with self.assertRaises(ValueError):
            read_html("https://example.org/p",allowed_hosts=["example.org"],opener=Opener(True))
    def test_fallback(self):
        class Client:
            def fetch(self,urls):
                return {"results":[{"url":urls[0],"text":"clean"}]}
        def parser(row,case):
            return {"product_id":"X","price":"10" if row["text"]=="raw" else None}
        f=tinyfish_fetch(Client(),parser,["example.org"],raw_reader=lambda *a,**k:"raw")
        self.assertEqual(f("tinyfish",{"offer_url":"https://example.org/p","product_id":"X"})["data"]["price"],"10")
