"""Read-only local report for the fictional checkout acceptance suite."""
from html import escape
import json

from examples.quote_acceptance import run_suite

_GROUPS = (
    ("Komplett offert och behörighet", ("reviewed_whole_cart", "approval_absent", "approval_for_wrong_delivery",
                                       "estimated_checkout", "catalog_price")),
    ("Gästkorg och åtkomst", ("access_blocked", "account_required", "no_quote", "rate_limited",
                             "guest_not_isolated")),
    ("Leverans, moms och tid", ("wrong_delivery", "wrong_postcode", "wrong_currency", "wrong_country",
                                "vat_missing", "stale", "future", "missing_timezone")),
    ("Varor, förpackning och belopp", ("wrong_quantity", "wrong_brand", "wrong_packs", "wrong_in_stock",
                                     "missing_article", "unknown_shipping", "total_does_not_add_up",
                                     "unexpected_sensitive_field")),
    ("Oberoende kontroll", ("no_manual_reference", "quote_cannot_verify_itself", "reference_time_mismatch",
                            "same_total_wrong_freight")),
)
_LABELS = {
    "reviewed_whole_cart": "Komplett offert mot manuell referens",
    "approval_absent": "Butiken är inte godkänd",
    "approval_for_wrong_delivery": "Godkännande gäller ett annat fraktsätt",
    "estimated_checkout": "Summan är bara en uppskattning",
    "catalog_price": "Priset kommer från en katalog",
    "access_blocked": "Butiken blockerar åtkomst",
    "account_required": "Kassan kräver konto",
    "no_quote": "Kassan lämnar ingen offert",
    "rate_limited": "Anropsgränsen nåddes",
    "guest_not_isolated": "Kassan använder en befintlig session",
    "wrong_delivery": "Fel fraktsätt",
    "wrong_postcode": "Fel postnummer",
    "wrong_currency": "Fel valuta",
    "wrong_country": "Fel leveransland",
    "vat_missing": "Moms är inte bekräftad",
    "stale": "Offerten har gått ut",
    "future": "Tidsstämpeln ligger i framtiden",
    "missing_timezone": "Tidszon saknas",
    "wrong_quantity": "Antalet stämmer inte",
    "wrong_brand": "Märket stämmer inte",
    "wrong_packs": "Förpackningsantalet stämmer inte",
    "wrong_in_stock": "Lagerstatus är inte bekräftad",
    "missing_article": "En artikel saknas",
    "unknown_shipping": "Frakten saknas",
    "total_does_not_add_up": "Delsummorna ger inte rätt total",
    "unexpected_sensitive_field": "Underlaget innehåller ett otillåtet fält",
    "no_manual_reference": "Manuell referens saknas",
    "quote_cannot_verify_itself": "Offerten återanvänds som sin egen referens",
    "reference_time_mismatch": "Offerten och referensen avlästes för långt isär",
    "same_total_wrong_freight": "Samma total men olika frakt",
}
_STYLE = """
:root{color-scheme:dark;background:#101827;color:#eef3ff;font:16px/1.5 system-ui}
body{max-width:55rem;margin:auto;padding:clamp(1rem,4vw,2.6rem)}
h1,h2,p{margin:0 0 .6rem} h1{font-size:clamp(1.75rem,5vw,2.7rem);line-height:1.15}
.eyebrow{color:#abd2ff;font-weight:650;letter-spacing:.03em}
a{color:#abd2ff} a:focus-visible,summary:focus-visible{outline:2px solid #a1e4c2;outline-offset:3px}
nav{display:flex;flex-wrap:wrap;gap:.8rem;margin-bottom:1.4rem}
.card,details{border:1px solid #52647e;border-radius:.8rem;background:#1e293b;margin-bottom:.75rem}
.card{padding:1rem;margin:1.1rem 0 1.6rem;border-left:4px solid #fcd98e}
details{padding:.75rem .9rem} summary{cursor:pointer;line-height:1.45}
summary strong{margin-inline-end:.65rem}
small,.muted{color:#c3d0e1} ul{list-style:none;padding:0;margin:.6rem 0 0}
li{display:grid;grid-template-columns: minmax(0,1.35fr) minmax(0,1fr);gap:.6rem;
padding:.5rem 0;border-top:1px solid #435676;overflow-wrap:anywhere}
.good{color:#a1e4c2}.bad{color:#ffb1ab}
@media (max-width:32rem){li{grid-template-columns:1fr;gap:.1rem}}
"""


def render(report, *, standalone=False):
    checks = report["checks"]
    lookup = {check["check"]: check for check in checks}
    blocks = []
    shown = set()

    def group(title, rows, *, opened=False):
        count = sum(row["pass"] is True for row in rows)
        rendered = []
        for row in rows:
            key = row["check"]
            label = escape(_LABELS.get(key, key))
            if row["pass"] is True:
                result = ("Matchade referensen i testet" if row["observed"] == "matches_independent_reference"
                          else "Avvisades som väntat")
                css = "good"
            else:
                result = "Oväntat resultat. Se JSON för detaljer."
                css = "bad"
            rendered.append(f'<li><span>{label}</span><span class="{css}">{result}</span></li>')
        expand = " open" if opened or count != len(rows) else ""
        return (f'<details{expand}><summary><strong>{escape(title)}</strong>'
                f'<small>{count} av {len(rows)} godkända prov</small></summary>'
                f'<ul>{"".join(rendered)}</ul></details>')

    for pos, (title, names) in enumerate(_GROUPS):
        rows = [lookup[name] for name in names if name in lookup]
        if rows:
            blocks.append(group(title, rows, opened=(pos == 0)))
            shown.update(row["check"] for row in rows)
    extras = [row for row in checks if row["check"] not in shown]
    if extras:
        blocks.append(group("Övriga prov", extras, opened=True))
    count, total = sum(check["pass"] is True for check in checks), len(checks)
    back = "" if standalone else '<a href="/">Till inköpslistan</a>'
    headline = "Alla prov gav väntat resultat." if count == total and total else "Minst ett prov behöver kontrolleras."
    return f"""<!doctype html>
<html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Offertprov | SmartPrice AI</title><style>{_STYLE}</style>
<body><main>
<nav aria-label="Navigering">{back}<a href="/offertprov">Kör om offertprovet</a>
<a href="/api/offertprov">Visa rapport som JSON</a></nav>
<p class="eyebrow">SMARTPRICE AI · LOKALT TEST</p><h1>Offertprov</h1>
<p class="muted">Kontroll av vilka fiktiva kassaunderlag SmartPrice ska godkänna eller avvisa.</p>
<section class="card" aria-label="Sammanfattning"><h2>{count} av {total} prov godkända</h2>
<p>{headline}</p><p><strong>Inga riktiga kassapriser.</strong> Inga butiker kontaktades. Resultatet visar
varken levande butiksåtkomst eller tillstånd från en butik, och påverkar inte prisrankningen.</p></section>
{"".join(blocks)}
</main></body></html>"""


def application(*, standalone=False, runner=None):
    runner = run_suite if runner is None else runner

    def serve(env, start_response):
        path = env.get("PATH_INFO")
        if env.get("REQUEST_METHOD") != "GET":
            status, body = "405 Method Not Allowed", {"error": "method_not_allowed"}
        elif path not in ("/offertprov", "/api/offertprov") and not (standalone and path == "/"):
            status, body = "404 Not Found", {"error": "not_found"}
        elif env.get("QUERY_STRING"):
            status, body = "400 Bad Request", {"error": "query_not_supported"}
        else:
            report = runner()
            status = "200 OK"
            body = report if path == "/api/offertprov" else render(report, standalone=standalone)
        html = isinstance(body, str)
        response = (body if html else json.dumps(body, ensure_ascii=False, allow_nan=False)).encode("utf-8")
        headers = [("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8"),
                   ("Content-Length", str(len(response))), ("Cache-Control", "no-store"),
                   ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                                               "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"),
                   ("X-Content-Type-Options", "nosniff")]
        start_response(status, headers)
        return [response]
    return serve
