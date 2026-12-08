import unittest
from decimal import Decimal
from providers.ecb import parse_rates

class ECBTests(unittest.TestCase):
    def test_cross_rates(self):
        rates = parse_rates('<root><Cube time="2026-12-08"><Cube currency="SEK" rate="11"/><Cube currency="USD" rate="1.1"/></Cube></root>')
        self.assertEqual(rates["USD"].sek_per_unit,Decimal(10))
        self.assertEqual(rates["SEK"].sek_per_unit,Decimal(1))
    def test_invalid_rate(self):
        with self.assertRaises(ValueError):
            parse_rates('<root><Cube time="2026-12-08"><Cube currency="SEK" rate="0"/></Cube></root>')
