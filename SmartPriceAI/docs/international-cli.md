 # International CLI

`smartprice international ARTICLE https://retailer.example/product --destination SE --delivery home --evidence quotes.json --csv quotes.csv`

Evidence is a JSON array of Quote records as defined in src/international.py. Each charge contains amount (decimal string), currency, vat_included and optional vat_rate. observed_on is ISO date. Verification flags require independent checkout review. TinyFish reachability is not checkout verification. ECB rates are indicative. CSV is created exclusively and preserves original quote and rates JSON; no automatic Sheets write, persistent outbox or automatic checkout extraction. Existing domestic schema unchanged. Tests mock TinyFish and ECB.
