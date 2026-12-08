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
- smartprice search "Bosch 0451103314"
- smartprice compare 0451103314 https://rearon.se/filter/oljefilter/oil-filter-bosch-0-451-103-314
- Add --export to compare to persist history and queue and attempt Sheets export.
- smartprice queue status
- smartprice queue flush
- smartprice --version
Default database ~/.smartprice/history.db. Use --db before subcommand to override.
Search and compare can consume existing API quota. No direct HTML opt-in exposed in CLI. Compare without --export does not persist observations. Queue flush processes one eligible batch; repeat after backoff. Doctor checks presence only, not validity. Structured-only offers remain provisional. No public release or authenticated live test yet.
