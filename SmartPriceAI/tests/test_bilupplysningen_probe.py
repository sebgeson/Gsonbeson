import unittest

from examples.probe_bilupplysningen_woo import extract


def cart():
    def money(**fields):
        return dict(currency_code="SEK", currency_minor_unit=2, **fields)

    return {
        "items": [{"id": 598, "quantity": 2}],
        "shipping_address": {"country": "SE", "postcode": "455 30"},
        "shipping_rates": [{"shipping_rates": [
            money(name="Testombud", price="4800", taxes="1200", selected=True)
        ]}],
        "totals": money(total_items="2400", total_shipping="4800", total_fees="0",
                        total_price="9000", total_tax="1800"),
        "has_calculated_shipping": True,
    }


class PublicStoreCartTests(unittest.TestCase):
    def test_candidate_remains_unreviewed_even_with_exact_basket_and_shipping(self):
        actual = extract(cart(), 598)
        self.assertEqual(actual["cart_total"], "90.00")
        self.assertEqual(actual["rate_options"][0]["shipping_incl_vat"], "60.00")
        self.assertEqual(actual["classification"], "cart_candidate_unreviewed")
        self.assertNotIn("checkout_reviewed", actual)

    def test_missing_rates_is_not_free_shipping(self):
        data = cart()
        data["shipping_rates"] = []
        self.assertEqual(extract(data, 598)["classification"], "cart_has_no_rates")

    def test_wrong_basket_destination_or_currency_is_rejected(self):
        for key, value in [
            ("items", [{"id": 598, "quantity": 10}]),
            ("shipping_address", {"country": "SE", "postcode": "11111"}),
            ("totals", dict(cart()["totals"], currency_code="EUR")),
        ]:
            with self.subTest(key=key):
                data = cart()
                data[key] = value
                with self.assertRaises(ValueError):
                    extract(data, 598)
