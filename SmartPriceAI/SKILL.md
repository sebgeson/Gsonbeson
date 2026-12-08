---
name: smartprice-core
description: Compare EU products, compatibility, quality and total cost.
---

Version 0.1.2. Använd vid begäran om produktjämförelser, reservdelar, prisvärdhet eller inköpslistor. Inte för automatiska köp.

## Standard

EU, leverans Sverige, SEK, svenska, nytt och begagnat. Kvalitet per krona prioriteras. Bilreservdelar, båtdelar, verktyg, byggmaterial, elektronik, begagnat och övrigt.

## Arbetsflöde

1. Identifiera behov, modell, EAN, OEM/artikelnummer, antal och krav. Fråga om kritiska uppgifter saknas.
2. Sök via tillgänglig webbsökning och godkända integrationer som TinyFish om ansluten. Eftersträva fem relevanta återförsäljare; redovisa faktisk täckning. Respektera åtkomstbegränsningar.
3. Matcha variant, skick, mått och kompatibilitet. Uteslut inkompatibla produkter från rekommendation; markera obekräftade som preliminära.
4. Verifiera produktpris, moms, frakt, lager, leveranstid, garanti och retur. Dokumentera källa, tidpunkt, valutakurs och eventuella importkostnader. Okända värden är inte noll.
5. Beräkna totalpris i SEK. Bedöm kvalitet med dokumenterade specifikationer och oberoende tester när tillgängliga. Jämför likvärdiga alternativ. Föreslagen viktning: kvalitet 35, pris 30, kompatibilitet 15, butik 10, leverans 5, garanti/retur 5 procent. Använd 0–100 per kriterium; prispoäng = 100 × lägsta verifierade jämförbara totalpris / aktuellt totalpris. Dokumentera bedömningsgrund; avstå definitiv poäng vid väsentliga dataluckor. Om kriterium är irrelevant, normalisera återstående vikter och redovisa dem. Viktning är preliminär tills användaren fastställer den.
6. Presentera mest prisvärda, billigaste verifierade och bästa kvalitetsalternativ samt relevanta begagnade. Ange produkt, artikelnummer, butik, pris, frakt, totalpris, lager, leverans, poäng, datakvalitet, direktlänk och kontrolltid. Redovisa blockerade källor.
7. Vid inköpslista, jämför kombinationer med verkliga fraktgränser och rabatter; markera ofullständiga beräkningar. Vid prisbevakning, begär godkännande innan schemaläggning.

## Lagring och gränser

Svara i chatten som standard. Notion-projektet används för godkända varaktiga beslut; Google Sheets för prisdata när destination finns och skrivning är godkänd. Ingen betalningsinformation, inga köp eller scheman utan godkännande. Hitta aldrig på uppgifter.

## Kontroll

Exempel: samma EAN i två butiker jämförs inklusive frakt; okänd frakt gör totalen preliminär. Reservdel utan säker passform kräver kontroll före rekommendation. Praktiska deltester genomförda; fullständig validering återstår.

## Valideringsregler v0.1.1

- Exkludera exempeldata, demofeeds och syntetiska priser även när de presenteras som aktuella. Läs källans metod och friskrivningar.
- Kräv exakt modell/EAN/OEM eller dokumenterad korsreferens före rankning. Avvisa irrelevanta sökträffar och byt till riktad text-/tillverkarsökning.
- Separera källans prisdatum, hämtningstid och direktverifiering. Aggregatorpriser är preliminära tills butik verifierats. Ej lagerförda varor får inte vinna köpbarhetsrankningen.
- Skilj produktkvalitet från erbjudandekvalitet; identiska produkter får samma produktkvalitet om skick och variant är lika. Okänd frakt, moms eller passform blockerar definitiv totalrankning.
- Prisformeln kräver positivt totalpris och jämförbara köpbara erbjudanden. Vid nollpris eller saknad referens avstå poäng. Begagnat jämförs separat efter skick och garanti.

## Valideringsregler v0.1.2

- Marknadsplats: deduplicera på plattform + annons-ID, inte URL-slug. Behåll motstridiga observationer med hämtningstid; använd färskaste verifierade pris, inte lägsta historiska pris.
- Separera auktionens utropspris från fast köppris; utropspris är aldrig garanterad slutkostnad. Lägg till obligatoriska avgifter och frakt utan dubbelräkning. Paket med tillbehör jämförs separat från lösa produkter.
- Extrahera uttryckligt kontantpris, inte delbetalning, tillbehörspris eller fraktpris. Vid tvetydighet avstå rankning.
- Valuta: dokumentera kurs, datum, momsbas och leveransland; lägg inte på moms igen på bruttopris. Syntetiska testkurser får aldrig användas som aktuella kurser.
