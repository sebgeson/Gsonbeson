# SmartPrice AI: kör den privata alphan

En inköpslista med artikelnummer, märke och fysiskt antal styr jämförelsen.
Använd söklänkarna om du vill söka själv och läs totalpriset i kassan
utan att beställa. Spara sedan granskade belopp i SmartPrice. Ombud och
hemleverans jämförs separat. Uppge inte namn, kontakt- eller betaluppgifter.

- Windows: följ START-HAR.txt från det byggda paketet och kör Starta-SmartPrice.cmd.
- Källkod: kör python -m examples.shopping_workflow NY-MAPP från SmartPriceAI.
  Det sparar listan lokalt. För en annan lista anger du en annan mapp.
- Separera giltiga kassor från förkalkyler och obekräftade katalogträffar.
  Vyn rankar bara kompletta, giltiga kassor. Det finns ingen automatisk
  kassahämtning, beställning eller Sheets-synk i den privata guidade alphan.

## Prov utan internet

    python -B -m unittest discover -s tests -q
    python -B -m examples.verify_alpha_replay
    python -B -m examples.open_private_alpha --offertprov --no-browser

Referensdata i synthetic/ är fiktiva och får inte användas för inköp. De kör
regressioner för bland annat saknad frakt, okänd packstorlek och utgångna priser.
Legacy-import för PostNord tar bara uttryckligen valt scope och redan granskad
evidens; de äldre kassafångsterna ingår inte i denna gren. Äldre publika produkt-
och fraktexempel som redan låg i main är varken kassafångster eller aktuella priser.
Katalogexemplet kräver en uttryckligt vald fil. Prova
`python -B -m examples.public_catalog_budget examples/synthetic/public-catalog-budget.json`.
Den fiktiva ögonblicksbilden visar inga priser utanför sin giltighetstid.

## Bygg ett paket

Verifieraren testar den uppackade ZIP-filen; på en Windows-körmiljö ska den
köras med --require-windows så att startfilerna också verifieras.

    python -B scripts/build_windows_alpha.py --out package --revision FULL_GIT_SHA
    python -B scripts/test_windows_alpha_package.py package/SmartPrice-Alfatest-KORT_SHA.zip --revision FULL_GIT_SHA
    python -B scripts/build_windows_acceptance_kit.py package/SmartPrice-Alfatest-KORT_SHA.zip --revision FULL_GIT_SHA --out acceptance

Det separata acceptanspaketet innehåller den oförändrade produkt-ZIP-filen,
startfilen för Windows-provet och LAS-MIG.txt. Riktig Windows-körning och
verklig butikshämtning får inte rapporteras som verifierade från Linux.
