# Två artiklar: verifiering av samfrakt

Prov 14 december 2026: två OSRAM Original 7506/P21W och två 5007/R5W,
455 30 Munkedal, PostNord Service Point. Inga köp, inga nya konton och
inga inskickade kontakt- eller betaluppgifter. Passform för en viss bil
kontrollerades inte.

| Butik | Bara 7506 | Bara 5007 | Gemensam kassa | Skillnad mot två order hos samma butik |
|---|---:|---:|---:|---:|
| Mekanika | 63 kr | 61 kr | **85 kr** (46 kr varor + 39 kr frakt) | 39 kr |
| Oljemagasinet | 88 kr | 88 kr | **107 kr** (38 kr varor + 69 kr frakt) | 69 kr |

- Mekanika: två stycklampor per artikel. Gemensam kassa avläst 01:45:47 UTC,
  separat R5W-kassa 01:45:53 UTC. [R5W, GL-5007](https://www.mekanika.se/produkt/glodlampa-r5w/gl-5007).
- Oljemagasinet: ett tvåpack per artikel. Gemensam kassa avläst 01:46:19 UTC,
  separat R5W-kassa 01:46:27 UTC. [R5W, OSR-50072BL](https://www.oljemagasinet.se/produkt/osram-original-r5w-2-pack).
- Postnummer och fraktklass matchar. Samma namngivna ombud verifierades inte.
  De separata P21W-priserna kommer från det tidigare kassaprovet samma natt.

CLI:n `review-list` ger **124 kr** för de billigaste verifierade separata
ordrarna. Med de två gemensamma kassorna bifogade via `--reviewed-cart`
jämför den i stället tre kompletta alternativ: **85, 107 och 124 kr**.
Kör `python -m examples.review_postnord_two_article` från SmartPriceAI för
att prova det daterade underlaget. Det hämtar inte nya priser och
utgångna observationer är inte köpunderlag.

`--reviewed-cart` kan anges flera gånger. Efter flaggan anges ren offentlig
kassalänk, tidsstämpel med tidszon, postnummer, fraktklass, valuta,
artikelnummer och antal (`7506=2,5007=2`), därefter varuvärde, frakt,
övriga avgifter (ange 0 om kassan visar noll) och total. Flaggan intygar att
hela kassan har granskats. Den hämtar eller styrker inte kassan på egen hand.
Fel korg, fel leverans, okänd butik, gamla priser och oförenliga dubletter
utesluts. Saknas en komplett separatplan går det inte att ange en besparing
mot separata ordrar även om en komplett gemensam kassa finns.

## Import av ny avläsning från webbläsaren

I den upprepade körningen tömdes den tidigare testkorgen hos Mekanika och
Oljemagasinets korg visade noll innan båda varukorgarna byggdes upp på nytt.
Molnwebbläsarens profil var densamma, så provet är inte en isolerad kallstart.
De utskrivna kassafälten sparades utan adress, kontaktuppgifter eller
sessionsvärden i `examples/postnord-two-cart-browser-export-2026-12-14.json`.

Från SmartPriceAI:

```bash
python -m examples.import_postnord_two_cart_capture \
  examples/postnord-two-cart-browser-export-2026-12-14.json \
  examples/s80-postnord-kassaprov-2026-12-14.json \
  examples/s80-postnord-r5w-2026-12-14.json --reviewed
```

Utan `--reviewed` visas bara avlästa fält, ingen ranking. Flaggan intygar att
kassorna redan granskats. Importen känner bara igen de två butikerna och den
här korgen, räknar fysiska lampor från styckvaror respektive tvåpack och stoppar
andra postnummer, fraktval och totalsummor som inte går ihop. Den startar inte
webbläsaren och använder inte butikernas privata API:er.

## Öppna inköpslistan i den privata demon

```bash
python -m examples.open_private_alpha \
  --purchase-list examples/s80-postnord-kassaprov-2026-12-14.json examples/s80-postnord-r5w-2026-12-14.json \
  --reviewed-capture examples/postnord-two-cart-browser-export-2026-12-14.json
```

`--reviewed-capture` ska bara användas efter att kassaunderlaget granskats.
Utelämna flaggan för att visa enbart separata beställningar. Vyn visar
varor, frakt och avgifter för varje komplett alternativ och visar bara
en besparing när det finns en jämförbar komplett separatplan. Äldre priser
rangordnas inte. **Läs om underlaget** läser de valda lokala filerna, inte
butikernas webbplatser. Befintligt läge för en enskild artikel är oförändrat.

## Färskhet i en redan öppen inköpslista

Listvyn räknar om det sparade underlaget när nästa granskade kassa löper
ut och när man återvänder till fliken. En utgången vinnare tas bort innan
det nya svaret renderas. Ett långsamt svar visas inte om dess egen
omprövningstid redan passerat. Ingen hämtning från butiker sker i vyn,
och en ny tid på en gammal inspelning får inte behandlas som en ny kassa.
Gränsen på 24 timmar är SmartPrices granskningsregel, inte en garanti
om att butiken håller sitt pris i 24 timmar.

## Gate för obemannad hämtning

- Verifiera med faktiskt ny, isolerad profil. En ny flik, ett nytt fönster
  eller en tömd varukorg är inte bevis för ny profil. Starta från noll i
  båda butikernas korgar och bekräfta det synligt före testet.
- Kör från publika produktsidor till visat checkoutbelopp med samma
  fyra fysiska lampor, postnummer och leveransklass. Körningen får
  inte använda någon annans korg, inloggning, persondata eller order.
- Spara faktiskt observerade rader, valuta, frakt och total med den
  verkliga observationstiden. Ingen gissning vid CAPTCHA, spärr,
  saknat ombudspris eller oklart belopp. Logga i stället att körningen inte
  gav verifierat resultat. Varken följda redirects eller tom korg ensamt
  visar vad som hände under hela körningen.
- Prova både omkörning från en till ny profil och ett kontrollerat
  avbrott där en butik saknar underlag. Rapportera separat vilken del som
  är dokumenterad offline, vilken som provats i styrd webbläsare och
  vilken som faktiskt gick obemannat. Importen får inte godkännas enbart
  på att råfilen gick att läsa. Produktionssynk och schemaläggning ingår
  inte i detta prov.

### Prova avbruten butikskörning utan att besöka butiken

En kopia av den sparade tvåbutiksfilen kan innehålla en känd kassarad
och en avgränsad felmarkör, till exempel
`{"url":"https://www.oljemagasinet.se/kassa","failure":"shipping_unconfirmed"}`.
Att lämna bort en butik helt ger i stället `capture_missing`.
Godkända felmarkörer är `checkout_unavailable`, `shipping_unconfirmed`
och `capture_timeout`. Inga fria felmeddelanden eller sessionslänkar
accepteras. Felmarkörer är rapporterat underlag, inte bevis för vad
som hände i butiken.

Kör från projektets SmartPriceAI-mapp med
`python -m examples.import_postnord_two_cart_capture KOPIA.json examples/s80-postnord-kassaprov-2026-12-14.json examples/s80-postnord-r5w-2026-12-14.json --allow-partial --reviewed`.
Kommandot exit 2 när inte båda samfraktskassorna kvalificerar, även om
en återstående kassa och separata köp kan jämföras. Utan
`--allow-partial` avvisas en ofullständig råfil. Utan `--reviewed`
ges ingen rankning. Den lokala inköpslistan visar butik för butik
vad som gick att granska och flaggar ofullständig täckning.

### Ett repeterbart offlineprov för alfan

Kör `python -B -m examples.verify_alpha_replay` från `SmartPriceAI`
eller öppna `SmartPriceAI/scripts/Verifiera-Alpha.cmd` på Windows.
`--json` returnerar maskinläsbara delresultat. Returkoden är 0 bara
om samtliga åtta kontroller godkänts, annars 1. Referensfilerna
kontrolleras med SHA-256 (normala Windows-radslut tillåts); ändrade
siffror eller tidsstämplar kan därför inte passera som gamla
referensresultat. Provet täcker full jämförelse, saknad frakt, saknad
kassa från båda, utgångna priser, felaktig kassatotal, krav på full
import och att API:t inte kan skriva eller byta underlagsfil via URL.

Körprovet använder en styrd klocka och sparade filer. Inga butikssidor
öppnas, inga portar behöver öppnas, inga notiser schemaläggs och
ingen produktionssynk görs. Rapporten markerar både livehämtning och
produktionssynk som inte testade även när alla offlinekontroller går igenom.

### Förkontroll med TinyFetch (läsning, ingen korgändring)

Från `SmartPriceAI`: `python -B -m examples.tinyfetch_checkout_preflight RESPONSE.json`.
Den kända officiella produktadressen kontrolleras för artikel-ID. En
tillgänglig produktsida är **inte** ett verifierat checkoutpris. En tom
kassa, åtkomstspärr, omdirigering, uteblivet svar eller totalsumma utan
verifierad korg kan aldrig generera en offert. Verktyget lämnar exit 2
för en i övrigt giltig läsrapport (checkout ej verifierad) och exit 1
för oläsbart underlag eller oväntade källor.

`--failure-markers` ger begränsade poster som inköpsvyn eller importens
delläge kan läsa. De innehåller inga sidtexter, sessionslänkar eller
priser. Granskade fristående ordrar kan visas separat om de fortfarande
är giltiga, men läsrapporten varken bekräftar eller ersätter dem.

Läsprovet 14 december 2026: Mekanikas två artikel-ID:n gick att läsa,
men Mekanikas publika kassa var tom. TinyFetch rapporterade blockerad
åtkomst vid Oljemagasinets båda produktsidor och kassa. Inga nya
samfraktsbelopp, inga inloggningar, inga köp, inga debiterade webbläsaranrop
och ingen produktionssynk.

### Förkalkyl från publika priser när kassan inte går att verifiera

Från `SmartPriceAI`: `python -B -m examples.public_catalog_budget`
(eller `--json`). Kodspåret är avsiktligt skilt från kassaimporten
och ger varken vinnare, besparing eller verifierad frakt till ett
postnummer. Gammalt eller framtida underlag visar inga belopp.
Inga butiker kontaktas när kommandot körs.

På [Oljemagasinets leveranssida](https://www.oljemagasinet.se/leveranser)
stod PostNord till utlämningsställe 69 kr. Deras publika
[P21W-tvåpack](https://www.oljemagasinet.se/produkt/osram-original-p21w-2-pack)
och [R5W-tvåpack](https://www.oljemagasinet.se/produkt/osram-original-r5w-2-pack)
gav en förkalkyl på 38 + 69 = 107 kr före eventuella avgifter.
[Mekanika](https://www.mekanika.se/support) hänvisar till det valda
fraktsättet i kassan; här kan därför bara varusumman 46 kr visas.
De äldre granskade kassaresultaten är en separat källa och uppdateras
inte av detta prov. Ingen publik dokumentation om ett kassapris-API
hittades på de granskade butikssidorna.

### Guidad manuell kontroll

Kör `python -B -m examples.guided_checkout_review fil.json` från
`SmartPriceAI`. Läs av en faktisk kassa själv och fyll i endast
testets postnummer, fysisk kvantitet, observationstid med tidszon
och beloppen som visas. Butiksadressen väljs från två fasta butiker;
inga sessionslänkar eller personuppgifter ska anges. Ta inte värden
från förkalkylen. Välj ett nytt filnamn: en befintlig fil skrivs inte
över och avbruten granskning sparas inte.

Till inköpsvyn: kör `python -B -m examples.open_private_alpha --purchase-list
examples/s80-postnord-kassaprov-2026-12-14.json examples/s80-postnord-r5w-2026-12-14.json
--manual-capture fil.json` i en rad. Lägg till `--manual-capture annan.json`
för andra butiken. Ange inte samma butik både som manuellt underlag och
som importerad webbläsarkorg. Nytt manuellt underlag märks ut tydligt;
det bevisar inte självständig insamling och löper ut på samma 24-timmarsgräns.

### Egna artiklar i den guidade granskningen

1. Skapa listan: `python -B -m examples.manual_basket egen-lista.json`.
   Ange svenskt postnummer och 1–50 exakta artikelnummer, märke samt
   fysiskt antal. `examples/custom-basket-example.json` innehåller
   tre påhittade artikelnummer utan prisdata.
2. Läs av en riktig kassa hos Mekanika eller Oljemagasinet för samma
   lista och valt bemannat PostNord-ombud. Kör guiden med
   `python -B -m examples.guided_checkout_review mekanika.json --basket egen-lista.json`.
   Den frågar om varje antal och kräver uttrycklig bekräftelse av
   märken, artikelnummer och att ingen extra rad finns.
3. Öppna den lokala vyn med
   `python -B -m examples.open_private_alpha --basket egen-lista.json --manual-capture mekanika.json`.
   Ange ytterligare `--manual-capture oljemagasinet.json` för den andra butiken.
   Läget jämför bara hela kassor. Det använder inte lampdemon eller äldre
   separatpriser. Det godtar inte annan artikel, annat märke, antal
   eller postnummer än aktuell lista. Utgångna belopp rankas inte.

Butikerna, SEK och leveransklassen är medvetet avgränsade i denna alfa.
Verktyget kontrollerar att underlaget stämmer med listans scope; det
verifierar inte passform, varumärkets äkthet eller livehämtning.
