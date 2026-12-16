# Data Center
Approved tabs: Products, Retailers, Observations, Price History, Comparisons, Shopping Lists, Test Results, Dashboard.
Observations columns A:K follow src.export.FIELDS; L is delivery_method. Unknown fees remain blank. Use RAW input for future API writes. Native Sheets import failed with INVALID_ARGUMENT; no destination ID verified. Do not enable automatic writes until destination and header checks succeed.

## Verifiera den fristående exporten

Kör `smartprice doctor --sheets domestic` mot den godkända testdestinationen
innan en kö töms. Den körningen skriver inget. Om den stannar på
`oauth_configuration` är anslutningen från den fristående processen inte
konfigurerad, även om samma blad går att läsa via en annan anslutning.
Spara eller skicka inte OAuth-uppgifter i git, loggar eller chatt.

Det lokala HTTP-provet `python -m unittest discover -s tests -p test_sheets_standalone_smoke.py`
använder en fiktiv rad och en server på loopback i stället för Google Sheets.
Det provar en skrivning, en säker omkörning, avvisad åtkomst och återhämtning
efter förlorat svar. Om uppläsningen visar två kopior av en köad rad markeras
den inte som klar och ingen ytterligare kopia skickas. Det är avsiktligt inte
ett bevis på verklig Google OAuth eller en verklig skrivning.

Observations innehåller inte fält för fysiskt antal eller leveranspostnummer.
Exportera inte tvålampskassornas varu- eller fraktpris som en styckobservation
i detta blad.

### Windows: återanvänd godkänd OAuth-åtkomst för testarket

Kör från SmartPriceAI:s källkodsmapp med PowerShell 7 och Python installerade.
Ange ID:t för det **separata** testarket:

```powershell
pwsh -NoProfile -File .\scripts\Test-SmartPriceSheets.ps1 -SpreadsheetId TESTARKETS_ID
```

Hjälparen läser den redan godkända Desktop-klientens JSON från Hämtade filer
och den krypterade åtkomsten från lokal appdata. Den startar inte ett nytt
OAuth-flöde och exporterar inga rader. Uppgifterna finns bara i den lokala
processens miljö under körningen, inte i argument, permanenta miljövariabler,
Git eller utdata. Låt båda filerna ligga lokalt utanför synkade mappar.
Windows kan bara dekryptera åtkomsten för det användarkonto som sparade den.
Om Google nekar en utgången åtkomst, godkänn på nytt lokalt utan att bredda
behörigheten för att komma runt felet.

CLI:n kontrollerar de tolv rubrikerna i Observations och returnerar felstatus
om kontrollen inte lyckas. Godkänt testark ger inte tillgång till Data Center.
