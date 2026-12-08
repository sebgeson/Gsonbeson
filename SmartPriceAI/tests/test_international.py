import unittest
from dataclasses import replace
from datetime import date,timedelta
from decimal import Decimal as D
from src.currency import Rate
from src.international import Charge,Quote,compare_quotes

class InternationalTests(unittest.TestCase):
    def setUp(self):
        self.day=date(2026,12,8)
        self.rates={c:Rate(c,D(v),self.day,"fixture") for c,v in [("EUR","11"),("SEK","1"),("NOK","0.95")]}
        zero=Charge(D(0),"SEK",True)
        self.q=Quote("x","DE","DE","SE","home",Charge(D(100),"EUR",False,D(".25")),Charge(D(10),"EUR",True),zero,zero,"fixture",self.day,True,True,True,True,True)
    def compare(self,*quotes,destination="SE"):
        return compare_quotes(quotes,self.rates,destination,"x","home",self.day)
    def test_mixed_vat(self):
        self.assertEqual(self.compare(self.q)["ranking"][0][1],D(1485))
    def test_rank(self):
        local=replace(self.q,retailer="SE",product=Charge(D(1200),"SEK",True))
        self.assertEqual(self.compare(self.q,local)["ranking"][0][0].retailer,"SE")
    def test_unknown_import(self):
        self.assertFalse(self.compare(replace(self.q,import_charges=None))["ranking"])
    def test_wrong_destination(self):
        self.assertFalse(self.compare(self.q,destination="NO")["ranking"])
    def test_norway(self):
        q=replace(self.q,destination="NO",import_charges=Charge(D(100),"NOK",True))
        self.assertEqual(self.compare(q,destination="NO")["ranking"][0][1],D(1580))
    def test_unverified(self):
        for field in ("deliverable","tax_verified","import_verified","compatible","in_stock"):
            self.assertFalse(self.compare(replace(self.q,**{field:False}))["ranking"])
    def test_stale_rate(self):
        self.rates["EUR"]=replace(self.rates["EUR"],observed_on=self.day-timedelta(days=8))
        self.assertFalse(self.compare(self.q)["ranking"])
    def test_unknown_vat(self):
        self.assertFalse(self.compare(replace(self.q,product=Charge(D(100),"EUR",None)))["ranking"])
