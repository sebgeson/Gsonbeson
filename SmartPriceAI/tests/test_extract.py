import unittest
from providers.extract import extract

class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.url="https://rearon.se/filter/test"
        self.text="# Oljefilter BOSCH 0 451 103 314\n\nUtlämningsställen\n89 kr\nHemleverans\n169 kr\n119 kr\n77 kr\ninkl. moms 25%\nI lager"
    def run_extract(self,text=None,url=None):
        return extract([{"url":url or self.url,"text":text or self.text}],"0451103314")
    def test_rearon(self):
        rows=self.run_extract()
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["price"],"77")
        self.assertEqual(rows[0]["shipping"],"89")
        self.assertIsNone(rows[0]["fees"])
    def test_wrong_article(self):
        self.assertEqual(self.run_extract(self.text.replace("314","315")),[])
    def test_wrong_host(self):
        self.assertEqual(self.run_extract(url="https://rearon.se.example.com/test"),[])
    def test_ambiguous_price(self):
        self.assertEqual(self.run_extract(self.text+"\n99 kr\ninkl. moms"),[])
    def test_mekonomen(self):
        rows=self.run_extract("224 kr\nPriser inkl. moms\nI lager\nFri frakt till butik\n**Artikelnummer**: 15-0451103314\n**Tillverkare**: Bosch","https://www.mekonomen.se/test")
        self.assertEqual(rows[0]["shipping"],"0")
    def test_autodoc(self):
        rows=self.run_extract("Artikelnummer: 0 451 103 314\nTillverkare: BOSCH\n82, 49 kr\nPris inkl. 25% moms","https://www.autodoc.se/test")
        self.assertEqual(rows[0]["price"],"82.49")
        self.assertIsNone(rows[0]["in_stock"])
        self.assertIsNone(rows[0]["shipping"])
