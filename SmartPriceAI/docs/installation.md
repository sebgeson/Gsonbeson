# Installation (experimental alpha)
Python 3.10+; from SmartPriceAI:
Windows: `py -m venv .venv` then `.venv\Scripts\python.exe -m pip install .`.
Linux/macOS: `python3 -m venv .venv` then `.venv/bin/python -m pip install .`.
Activate the environment or invoke its smartprice executable directly.
Set environment variables securely using your OS or secret manager:
TINYFISH_API_KEY, SMARTPRICE_SPREADSHEET_ID, GOOGLE_CLIENT_ID, GOOGLE_REFRESH_TOKEN, optional GOOGLE_CLIENT_SECRET and SMARTPRICE_DB.
Do not commit credentials or paste them into shell history. Existing authorized OAuth credentials required.
Commands:
- smartprice doctor
- smartprice doctor --sheets international
- smartprice search "Bosch 0451103314"
- smartprice compare 0451103314 https://rearon.se/filter/oljefilter/oil-filter-bosch-0-451-103-314
- Add --export to compare to persist history and queue and attempt Sheets export.
- smartprice queue status
- smartprice queue flush
- smartprice --version
Default database ~/.smartprice/history.db. Use --db before subcommand to override.
Search and compare can consume existing API quota. No direct HTML opt-in exposed in CLI. Compare without --export does not persist observations. Queue flush processes one eligible batch; repeat after backoff. Structured-only offers remain provisional. No public release or authenticated live test yet.

## Check Google Sheets before exporting

Run `smartprice doctor` for an offline configuration check. Run `smartprice doctor --sheets international` for the international tab, or use `--sheets domestic` for the domestic tab. The opt-in check refreshes the configured Google OAuth token, reads row 1 of the selected tab, and compares it with the exporter’s expected header. It does not read observations, write to Sheets or use TinyFish.

Success reports `sheets.ok: true` and the number of header columns. A failure exits with code 1 and reports which stage failed: spreadsheet configuration, OAuth configuration, OAuth refresh, sheet read or header comparison. HTTP failures include the status code. The command does not print credential values or Google error bodies.

Use an existing Google OAuth client and refresh token authorized by the Google account that has access to the configured spreadsheet. For setup, see [Google’s desktop OAuth guide](https://developers.google.com/identity/protocols/oauth2/native-app) and [Sheets access scopes](https://developers.google.com/workspace/sheets/api/scopes). A successful read leaves append access and live export unverified.
