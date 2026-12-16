# Fiktiva testdata för kassaflödet

De här filerna är handgjorda testdata, inte sparade kassor eller skärmbilder.
Beloppen, tidslinjen, postnumret 12345 och eventuellt ombudsnamn är
provvärden. Vissa butik-, fraktsätts- och artikelbeteckningar är kvar
eftersom äldre adaptrar matchar de synliga etiketterna exakt.
Inga webbadresser öppnas. Inga belopp här är priser för en verklig order.

- article-a, article-b, two-cart: samfrakt mot separata ordrar, låsta belopp,
  utgångstider, tom och delvis hämtad kassa, ändrad totalsumma, fel antal och
  fel leveranssätt. Rätt totalsummor i provet: 165, 183 och 210 kr.
- unconfirmed-pack, unverified-alternatives, minimum-goods och browser-probe:
  minsta order, packstorlek, valuta, frakt och isolerad profil.
- Övriga filer: inaktiva källor, okänd frakt, scope för hemleverans och
  att ofullständiga rader inte får vinna prisrankningen.

Kör från projektets SmartPriceAI-mapp:
  python -B -m unittest discover -s tests -q
  python -B -m examples.verify_alpha_replay --json

Den här grenen innehåller inte de äldre kassafångsterna. Katalogen ersätter
dem i regressionstesten. Kassaproven ligger inte i Windows-ZIP-filen.
