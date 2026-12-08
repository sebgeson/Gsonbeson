# International comparisons

Use the CLI to compare destination-specific checkout quotes for EU countries and Norway. SmartPrice checks that the requested product pages are reachable through TinyFish and uses ECB reference rates to express eligible prices in SEK. Each charge has its own currency and VAT basis. Checkout costs, product compatibility and import costs need independently reviewed evidence for the selected destination and delivery method.

```sh
smartprice international PRODUCT_ID https://shop.example/item --destination NO --delivery home --evidence quotes.json --csv comparison.csv
```

Provide a JSON array of reviewed quotes. This sample uses fictional values. Set `observed_on` to the checkout inspection date and use the exact source URL passed to the command. Decimal strings preserve the original amounts.

```json
[
  {
    "product_id": "PRODUCT_ID",
    "retailer": "Example Shop",
    "dispatch_country": "SE",
    "destination": "NO",
    "delivery_method": "home",
    "source": "https://shop.example/item",
    "observed_on": "2026-12-08",
    "condition": "new",
    "product": {"amount": "100.00", "currency": "EUR", "vat_included": true},
    "shipping": {"amount": "10.00", "currency": "EUR", "vat_included": true},
    "fees": {"amount": "0", "currency": "EUR", "vat_included": true},
    "import_charges": {"amount": "0", "currency": "NOK", "vat_included": true},
    "deliverable": true,
    "tax_verified": true,
    "import_verified": true,
    "in_stock": true,
    "compatible": true
  }
]
```

Use `null` for an unknown charge and record zero only when supported by evidence. For a pre-tax charge use `"vat_included": false` and supply the verified decimal `vat_rate` such as `"0.25"`. Use JSON booleans (`true` or `false`) for all five eligibility fields. The ranker requires verified costs and eligibility. Quote and rate dates default to a maximum age of seven days.

For each source and condition, the latest evidence date that is not in the future takes precedence. Repeated copies of the same quote collapse into one. Conflicting quotes on that date are held out until reviewed. The JSON output lists evidence errors with 1-based array positions in `evidence_issues` and sources that yielded no selected quote in `unconfirmed_sources`. The ranking covers new items. The CSV preserves each selected quote and the original charge components.

The international command saves selected evidence in local history. Add `--export` to queue and attempt delivery to Google Sheets. See [international storage](international-storage.md) for queue operations.
