import unittest
from unittest.mock import Mock
from providers.hybrid import collect_hybrid, direct_html

class HybridTests(unittest.TestCase):
    def setUp(self):
        self.url="https://rearon.se/test"
        self.fish=Mock()
        self.fish.fetch.return_value={"results":[{"url":self.url,"text":""}],"errors":[]}
        self.direct=Mock(return_value='<script type="application/ld+json">{"@type":"Product","sku":"x","offers":{"@type":"Offer","price":"10","priceCurrency":"SEK"}}</script>')
    def test_opt_in(self):
        result=collect_hybrid(self.fish,[self.url],"x",allowed_hosts=["rearon.se"],direct=self.direct)
        self.assertEqual(len(result["rows"]),1)
        self.assertFalse(result["rows"][0]["direct_verified"])
    def test_default_deny(self):
        collect_hybrid(self.fish,[self.url],"x",direct=self.direct)
        self.direct.assert_not_called()
    def test_blocked(self):
        self.fish.fetch.return_value={"results":[],"errors":[{"url":self.url,"error":"bot_blocked"}]}
        result=collect_hybrid(self.fish,[self.url],"x",allowed_hosts=["rearon.se"],direct=self.direct)
        self.direct.assert_not_called()
        self.assertEqual(result["issues"][0][1],"bot_blocked")
    def test_challenge(self):
        self.direct.return_value="CAPTCHA"
        self.assertFalse(collect_hybrid(self.fish,[self.url],"x",allowed_hosts=["rearon.se"],direct=self.direct)["rows"])
    def test_unapproved_host(self):
        with self.assertRaises(ValueError):
            direct_html("https://example.com",["example.com"])
    def test_primary(self):
        self.fish.fetch.return_value={"results":[{"url":self.url,"text":"# Oljefilter BOSCH 0 451 103 314\n77 kr\ninkl. moms 25%"}],"errors":[]}
        self.assertTrue(collect_hybrid(self.fish,[self.url],"0451103314",allowed_hosts=["rearon.se"],direct=self.direct)["rows"])
        self.direct.assert_not_called()
