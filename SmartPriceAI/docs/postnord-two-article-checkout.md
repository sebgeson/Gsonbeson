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
