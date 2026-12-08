import unittest
from src.export import sheet_rows, export_csv, FIELDS

class ExportTests(unittest.TestCase):
    def test_unknown_and_zero(self):
        row = sheet_rows([{"price":0,"shipping":None}])[1]
        self.assertEqual(row[FIELDS.index("price")],0)
        self.assertEqual(row[FIELDS.index("shipping")],"")
    def test_formula_injection(self):
        self.assertEqual(sheet_rows([{"retailer":"=1+1"}])[1][1],"'=1+1")
    def test_csv_escaping(self):
        self.assertIn('"A,B"',export_csv([{"retailer":"A,B"}]))
