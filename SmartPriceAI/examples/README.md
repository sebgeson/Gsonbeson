# Examples

Synthetic test fixtures are not live retailer prices.

### Private alpha smoke test: Textar 95002400

Run `python -m examples.web_demo examples/s80_alpha_observations.json`, open
`http://127.0.0.1:8080/` and search for `95002400`. This is a fixed observation,
not a live quote. Expect zero ranked offers and one product price with an
unknown total. The product is TEXTAR DOT 4, 0.5 L per bottle; the test basket
requires two bottles. The observed subtotal (178 SEK) does not include
destination-specific delivery or other fees. Do not select a cheapest shop.
See the product source in the snapshot; automated store fetches were blocked.

For the later checkout replay use
`python -m examples.web_demo examples/s80_alpha_checkout_2026-12-13.json`.
Search for `95002400`. It compares one dated scope only: two 0.5 L bottles,
PostNord pickup-point delivery, postal code 45530. Vorto shows 277 SEK
(178 SEK goods + 99 SEK shipping). Trodo and AUTODOC had lower unit prices
but did not produce confirmed final totals without further checkout details.
They must stay outside the ranked list. Bilpart's 103.22 SEK was collection
in Gothenburg and was not a comparable delivered quote. These observations
were manually gathered before placing an order; none are live API results.
Do not mix snapshots covering different baskets, postcodes or delivery methods.

For the second S80 article use
`python -m examples.web_demo examples/s80_alpha_brake_hose_2026-12-13.json`
and search for `6T46720`. Expect one confirmed manual checkout quote (153 SEK)
and one unranked price (79 SEK before shipping). The replay verifies product
identity, not installation fit against a VIN. The API does not produce a joint
ranking for the same product across mixed quantities, postcodes or delivery
methods; callers may pass all three of `quantity`, `postcode`, and
`delivery_method` to select one scope. Synthetic test prices are not offers.

### Private alpha: OSRAM 7506 checkout replay

Run `python -m examples.open_private_alpha` from SmartPriceAI (Python 3.10+).
The browser opens on localhost with the sample article preselected. Use
`--no-browser` to print the local URL instead. This demo ranks dated, manually
reviewed checkout snapshots, not live offers. The historical PostNord home
delivery sample for two OSRAM P21W 7506 bulbs to 45530 retains AK24 at 118 SEK.
Vorto's observed 167 SEK is preserved in the raw archive but not ranked: the
retail pack size remains unconfirmed. iParts and Mekonomen lack confirmed
shipping in this scope. Winparts required at least ten. For the later matched
PostNord service-point pair, use the separate checkout-evidence fixture below.

### Live checkout evidence (validation only, no network)
`python -m examples.review_checkout examples/s80_live_attempt_2026-12-13.json`
replays the recorded TinyFish failures for AK24 and Vorto. It must report two
blocked fetches and no winner, without copying prices from the offline demo.
For already independently reviewed checkout evidence, the same command validates
a single exact basket and ranks only fresh, complete prices. Each offer needs
quantity, delivery method, postcode, brand/SKU, source URL, time with timezone,
stock, minimum order, VAT status, unit price, shipping, fees (explicit zero if
confirmed), total, and checkout_reviewed=true. The command does not obtain
or independently attest a checkout quote, and falling back to search snippets
cannot make a price verified.

Open the same web prototype with reviewed evidence instead of its normal sample:
`python -m examples.open_private_alpha --checkout-evidence examples/s80_live_attempt_2026-12-13.json`.
This mode rechecks offer age on every request and never substitutes the archived
snapshot if the current evidence lacks two verified stores.

### Public Store API pilot

`python -m examples.probe_bilupplysningen_woo` runs one explicitly configured
two-bulb basket test against the documented WooCommerce Store API. It uses a
new anonymous basket, no credentials, and only the generic destination
(country/city/postcode); it never calls an order or payment endpoint and
clears the temporary cart after reading it. It does not follow redirects or
log the cart token. For the captured test see
`s80_bilupplysningen_live_cart_2026-12-13.json`. The Store API returned 135 SEK
including VAT with DSV service-point delivery and zero current cart fees.
Treat it as cart evidence, not an independently reviewed checkout or a
comparable PostNord home-delivery offer. Do not mix it into the replay's
verified home-delivery ranking. Tests use synthetic responses and don't
contact the merchant.

### PostNord browser-checkout capture (13 December 2026)

`s80_postnord_checkout_capture_2026-12-13.json` is a dated capture from the two
merchant checkout UIs, collected by browser automation from two prepared test carts.
Only the generic delivery destination and delivery option were supplied; no order,
account registration, payment, or merchant API call ran. This snapshot does not
create a live browser session and is not an unattended provider integration.

`python -m examples.review_checkout examples/s80_postnord_checkout_capture_2026-12-13.json`
or `python -m examples.open_private_alpha --checkout-evidence examples/s80_postnord_checkout_capture_2026-12-13.json`
reads it through the existing freshness gate. One order unit must represent one
physical item when the capture has an explicit package field. Vorto's two checkout
units and catalog pack count of 10 are both recorded; it is not ranked until the
sellable unit is confirmed. Earlier observations without a package field remain
compatible with the older manually reviewed evidence format.

`s80_postnord_alternatives_2026-12-13.json` preserves non-ranked observations.
For an explicit pack, `quantity` means physical pieces, `order_quantity` is the
number of sellable packs, and input `price` is per sellable pack. Output includes
both unit prices. A declared settlement currency must match the comparison
currency; a converted display price does not override the settlement currency.

`s80_postnord_comparison_2026-12-13.json` contains the first matching PostNord
service-point pair for this benchmark after resetting the two test carts:
Mekanika (two singles) and Oljemagasinet (one confirmed two-pack). The exact
pickup point was only exposed by Oljemagasinet. BAUHAUS remains an audit record,
not an offer: its minimum goods subtotal disables checkout for this basket.
The validator measures an explicit basket floor against goods before freight.

### Importing a repeat run of the fixed OSRAM browser benchmark

`s80_postnord_browser_run_2026-12-13.json` records an automated second run
starting with verified empty test carts. No steps were corrected during the run.
A fresh, isolated cookie profile was not established; new tabs showed the old
test cart state before it was reset. This does not claim independent scheduling,
a merchant API, or a zero-cookie cold start.

`python -m examples.import_postnord_probe CAPTURE.json > evidence.json`
converts the reviewed-source benchmark format without network access. The
import refuses wrong scope, incomplete or duplicate runs, inconsistent prices,
and old captures. Add `--reviewed` only after a person reviews both source
checkouts. Pass the resulting file to `examples.open_private_alpha --checkout-evidence`.

For the cold-start acceptance test only, run the same importer with
`--reviewed --require-cold-start`. It refuses the historical shared-profile
capture above, a missing isolation report, nonempty starting carts or any
manual correction. Output keeps these declarations under `capture_context`
separately from each offer's review status. The flag checks the recorded
evidence; it does not inspect a live browser or establish that a declared
profile was really isolated. The reviewer must check that separately.

The hybrid capture `s80-postnord-kassaprov-2026-12-14.json` records a browser
checkout read and a manually reviewed checkout image. The demo labels each
source separately when serving fresh, reviewed offers via `--checkout-evidence`.
Unrecognized provenance is omitted, and the label never changes the ranking.

### Review a shopping list without guessing combined freight

`python -m src.cli review-list ARTICLE1.json ARTICLE2.json` takes the same
reviewed checkout JSON files as the single-article demo, one file per article.
Use the same currency, postcode and delivery method for them all. The plan
adds the lowest verified quote for each **separate** order, with its own
shipping even when the seller repeats. It does not claim that a combined cart
costs the same or that unverified stores are dearer. With incomplete data it
lists missing articles, provides only the known subtotal and exits with code
2. No websites, Google Sheets, or local database are opened by the command.

The two dated, real inputs `s80-postnord-kassaprov-2026-12-14.json` and
`s80-postnord-r5w-2026-12-14.json` produce 124 SEK as separate orders when
fresh. A separately measured combined Mekanika cart was 85 SEK, and the same
four lamps as a combined Oljemagasinet cart were 107 SEK. Those are observed
combined checkout amounts, not output of the separate-order planner. See
`../docs/postnord-two-article-checkout.md`. This is not a fitment check.

To compare those already reviewed combined carts with the separate orders, run
`python -m examples.review_postnord_two_article`. The shortcut passes two
explicit `--reviewed-cart` records to the same CLI and does not fetch or update
anything. After the quotes expire, the shortcut does not recommend a seller.

### Egen inköpslista med PostNord-hemleverans (AK24)

Skapa en lista med `python -B -m examples.manual_basket lista.json --delivery home`.
Utan flaggan gäller bemannat PostNord-ombud (Mekanika och Oljemagasinet), som
för gamla listor. Hemleveranslistan använder bara AK24. I dess kassa ska
**Leverans hem eller till företaget POSTNORD** vara valt, inte paketbox,
ombud eller FedEx. Bekräfta rätt artiklar, antal, postnummer och totalsumma
i SEK inklusive moms innan du sparar:

```sh
python -B -m examples.guided_checkout_review ak24.json --basket lista.json
python -B -m examples.open_private_alpha --basket lista.json --manual-capture ak24.json
```

Skapa en separat lista för varje leveranssätt. Guiden blandar inte fraktklasser,
beräknar inte separata ordrar och kallar inte en ensam butik billigast.
Underlaget gäller högst 24 timmar från den faktiska observationen. Guiden
hämtar inga nya priser och lägger inga beställningar.

### Ett arbetsflöde för en hel inköpslista

Kör `python -B -m examples.shopping_workflow JÄMFÖRELSEMAPP`. Skapa eller
återöppna en lista, välj bemannat PostNord-ombud eller hemleverans, ta fram
söklänkar för exakta märken och artikelnummer, spara butikskassor som du
faktiskt har granskat och öppna jämförelsen. Skapa en annan mapp för en
annan lista, ett annat postnummer eller ett annat fraktsätt.

Söksteget ger klickbara/kopierbara externa söklänkar, inte en automatiskt
inhämtad katalog eller kassa. Inget nätanrop sker innan du själv öppnar en
söklänk. Länken överför bara butik, märke och artikelnummer, inte postnummer
eller antal. `--links-json` skriver länkarna utan att öppna dem.

Guidad registrering sparar varje observation utan att skriva över den
tidigare. Bara en butiks senaste giltiga observationsdata används. Om en
butiks filer är ogiltiga eller motstridiga visas det för den butiken utan att
övrigas kassor försvinner. Underlag med utgången observation rankas inte.
`--view --no-browser` startar den lokala vyn utan att öppna den i webbläsaren.
Ingen beställning, molnsynk eller obemannad kassainsamling ingår.

#### Automatisk katalogsökning

Välj **4) Sök katalogen med TinySearch** eller kör
`python -B -m examples.shopping_workflow MAPP --catalog-search`.
Det kräver en redan konfigurerad `TINYFISH_API_KEY`; söklänkarna fungerar utan den.
TinySearch är enligt [leverantörens prislista](https://www.tinyfish.ai/pricing)
gratis inom de publicerade gränserna. SmartPrice gör högst 20 sökanrop per
körning, avbryter vidare anrop vid kvot- eller åtkomstfel och använder aldrig
TinyAgent eller TinyBrowser. Bara butik, märke och artikelnummer skickas.

Resultat visas i **Katalogträffar** i jämförelsevyn. Ett omnämnande på en
kategorisida är en svagare ledtråd än en möjlig produktsida. Båda behöver
kontrolleras: pris, lager, antal i förpackningen och passform är inte
validerade. Katalogträffar deltar aldrig i ranking, även om en sökträff
innehöll ett pris. Om leverantören inte hittar något betyder det inte att
butiken saknar artikeln. Resultatet sparas lokalt för samma lista i högst
24 timmar. Inga anrop görs när vyn bara öppnas eller uppdateras.

### Lokalt acceptansprov för en framtida kassaoffert

Kör `python -B -m examples.quote_acceptance` eller lägg till `--json`.
Provet kör 30 fall med fiktiva uppgifter. En komplett gästkassa matchas mot
en separat, manuellt granskad referens. Testet avvisar bland annat en
icke godkänd butik/fraktklass, blockerad åtkomst, saknad frakt, fel artikel,
förpackning eller antal, fel land/postnummer, gammal offert, oklar moms
och totalsummor som inte stämmer. Det kontrollerar även delbeloppen när
två offerter råkar ge samma total.

Endast det lokala provet får godkännas. Det öppnar inga nätverksanslutningar,
kopplar inte in ett butiks-API, påverkar inte prisrankningar och kan inte
lägga en beställning. I en framtida pilot måste butikens verkliga tillstånd,
gästkorgens isolering, anslutningens identitet och den oberoende referensen
verifieras utanför testet. Etiketter i JSON eller en grön testrad är inte
ett bevis på de sakerna. Bekräfta autentisering, fraktsätt och eventuella
avgifter med den aktuella butiken innan en adapter skrivs.

#### Visa offertprovet i SmartPrice

Välj **Visa offertprov (lokalt test)** i jämförelsevyn. Den separata sidan
visar samtliga senast körda fiktiva fall, grupperade efter vad som testas,
inklusive vad som avvisades som väntat. **Kör om offertprovet** kör samma
nätverksfria kontroll på nytt. **Visa rapport som JSON** hämtar provets
maskinläsbara resultat via det lokala gränssnittet.

Utan inköpslista kan vyn startas med `Visa-Offertprov.cmd` i Windows eller
`python -B -m examples.open_private_alpha --offertprov`. Lägg till
`--no-browser` för testkörning utan att starta en webbläsare. Rapporten
ändrar inte listan, kontaktar ingen butik och påverkar inte rankningen.


#### Rätta en ny inköpslista vid inmatning

Om ett fält inte godkänns kan du fylla i det igen direkt. Tidigare rader
behålls medan du skriver. Avbryter du innan listan är klar sparas ingen
ofullständig lista.

I offerternas webbvy visas giltiga priser även om någon rad saknar
leveransuppgifter. Rader med olika kompletta leveransvillkor rankas
fortfarande inte ihop.

### Bygg den fiktiva Windows-alfan

Från `SmartPriceAI` kör du `python -B scripts/build_windows_alpha.py
--out package --revision <full Git-commit>`. Använd ett rent källträd
för den revisionen. ZIP-filen och SHA-256 anges av byggkommandot.
Kör sedan `python -B scripts/test_windows_alpha_package.py
package/SmartPrice-Alfatest-<sha7>.zip --revision <full Git-commit>`.

GitHub Actions bygger arkivet två gånger och provar de uppackade
Windows-startfilerna på Python 3.10. Ingen historisk kassafångst, nyckel
eller inköpslista ingår, och jobbet kontaktar inga butiker. ZIP:en
publiceras inte automatiskt. Vid leverans måste dess SHA-256 matcha
`WINDOWS_ZIP_VERIFIED_SHA256` från det godkända jobbet.
