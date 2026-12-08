# International CLI

`smartprice international ARTICLE https://retailer.example/product --destination SE --delivery home --evidence quotes.json --csv quotes.csv`

Evidence is a JSON array of Quote records as defined in src/international.py. Each charge contains amount (decimal string), currency, vat_included and optional vat_rate. observed_on is ISO date. Verification flags require independent checkout review. TinyFish reachability is not checkout verification. ECB rates are indicative. The CSV is created exclusively and preserves the original quote and rates JSON. For reviewed evidence, `--export` queues and attempts delivery to the separate international sheet. Run `smartprice doctor --sheets international` first to check Google OAuth and the destination header through the same CLI client. The check is read-only. See [installation](installation.md) for credential setup and [international storage](international-storage.md) for queue recovery.
