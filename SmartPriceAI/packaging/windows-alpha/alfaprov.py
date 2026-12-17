"""Private guided alpha and its separate fictional, offline test mode."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import webbrowser
from wsgiref.simple_server import make_server

from examples import shopping_workflow as workflow
from examples.manual_basket import SERVICE
from examples.quote_acceptance import run_suite
from src.web_results import results as visible_offers

FIXTURE = Path(__file__).with_name("alfadata.json")
BANNER = """<section class="summary" aria-label="Testläge">
<strong>TESTLÄGE · FIKTIVA KASSOR</strong>
<p>Butiksnamnen är platshållare. Beloppen är påhittade och får inte användas för inköp.</p>
<p><a href="/">Två giltiga testkassor</a> · <a href="/utgangen">Utgången testkassa</a> · <a href="/offertprov">Offertprov</a></p>
</section>"""
MENU = "2) Spara fiktiv kassa  3) Visa jämförelse  5) Markera kassa som spärrad  0) Avsluta"

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def response(app, path):
    state = []
    data = b"".join(app({"REQUEST_METHOD": "GET", "PATH_INFO": path, "QUERY_STRING": ""},
                        lambda status, headers: state.append(status)))
    require(state == ["200 OK"], f"Fel vid läsning: {path}")
    return data

def fixture_data():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    require(data["test_only"] is True, "Paketet kräver fiktiva testdata.")
    return data

def setup(directory, data, now):
    postcode, items, carts = data["postcode"], data["items"], data["carts"]
    stamp = now.isoformat(timespec="seconds")
    values = ["1", postcode, "2"]
    for index, row in enumerate(items):
        values += [row["sku"], row["brand"]]
        if index == 1:
            values.append("")  # A blank quantity must retry only this field.
        values.append(str(row["quantity"]))
    def review(cart, qty="2", postal=postcode, freight=None):
        start = ["2", cart["slot"], stamp, postal, qty, "3", "ja", "ja"]
        end = [cart["goods"], cart["shipping"] if freight is None else freight, cart["fees"], cart["total"]]
        if qty != "2" or postal != postcode or freight == "":
            return start + end
        return start + end + ["ja", "ja"]
    # Reuse the production prompts, parser, and session store.
    values += ["1"]
    values += review(carts[0], qty="9")
    values += review(carts[0], postal="54321")
    values += review(carts[0], freight="")
    values += review(carts[0]) + review(carts[1]) + ["0"]
    answers, output = iter(values), []
    result = workflow.run(workflow.Session(directory), lambda _: next(answers), output.append, no_browser=True,
                          get_search=lambda: None)
    require(result == 0 and next(answers, None) is None, "Oväntat slut på det guidade flödet.")
    require(output.count("Ogiltigt fysiskt antal.") == 1, "Tomt antal ska gå att rätta på plats.")
    require(sum(s.startswith("Kassan sparades inte:") for s in output) == 3, "Tre felaktiga underlag ska avvisas.")
    require(sum(s.startswith("Kassa sparad") for s in output) == 2, "Två fiktiva kassor ska sparas.")
    require(sum("https://www.google.com/search?" in s for s in output) == 4,
            "Förväntade fyra kandidatlänkar utan att öppna någon.")
    return workflow.Session(directory)

def payload(app):
    return json.loads(response(app, "/api/purchase-plan"))

def check(data, app, session, clock):
    before = {p.name: p.read_bytes() for p in session.path.glob("*.json")}
    normal = payload(app)
    expected = [c["total"] + ".00" for c in data["carts"]]
    require(normal["status"] == "compared" and [o["total"] for o in normal["options"]] == expected and
            [o["total"] for o in normal["best_options"]] == expected[:1], "Fel i prisjämförelsen.")
    require(payload(workflow.Session(session.path).app(clock=lambda: clock)) == normal,
            "Sparad lista eller totalsummor ändrades vid återöppning.")
    require({p.name: p.read_bytes() for p in session.path.glob("*.json")} == before,
            "En läsning ändrade sparade filer.")
    stale = workflow.Session(session.path.parent / "utgangen")
    basket = session.read()
    stale.start(basket)
    for i, cart in enumerate(data["carts"]):
        fields = {k: v for k, v in cart.items() if k != "slot"}
        observed = clock - (timedelta(days=2) if i == 0 else timedelta(minutes=1))
        stale.save_review(dict(fields, observed=observed.isoformat(timespec="seconds"), postcode=basket["postcode"],
                               items=basket["items"], delivery=SERVICE, currency="SEK", vat_included=True,
                               checkout_available=True),
                          basket)
    stale_app = stale.app(clock=lambda: clock)
    bad = payload(stale_app)
    require(bad["status"] == "only_complete_option" and [o["total"] for o in bad["options"]] == expected[1:] and
            any(x["reason"] == "stale_or_future" for x in bad["excluded_combined_carts"]),
            "Den utgångna kassan ska avvisas utan att den andra försvinner.")
    sample = dict(product_id="DEMO-A17", verified=True, identity_match={"matched": True},
                  currency="SEK", stock="in_stock", quantity=2, postcode="12345",
                  delivery_method="ombud", total="240")
    partial = dict(sample, postcode="", total="100")
    wrong_scope = dict(sample, delivery_method="hemleverans", total="110")
    require(visible_offers([partial, sample], currency="SEK") == [sample],
            "En ofullständig rad får inte dölja en fullständig offert.")
    require(not visible_offers([wrong_scope, sample], currency="SEK"),
            "Två olika leveransvillkor får inte rankas ihop.")
    quote = run_suite()
    require(quote["passed"] == 30 and quote["network_requests"] == 0 and not quote["rankable"],
            "Offertprovet matchar inte facit.")
    return stale_app

def demo_app(normal, stale=None):
    def app(env, start_response):
        path = env.get("PATH_INFO", "")
        target, mapped = normal, path
        if stale is not None and path in ("/utgangen", "/api/utgangen"):
            target = stale
            mapped = "/" if path == "/utgangen" else "/api/purchase-plan"
        state = []
        raw = b"".join(target(dict(env, PATH_INFO=mapped), lambda status, headers: state.append((status, headers))))
        status, headers = state[0]
        if status == "200 OK" and mapped == "/":
            page = raw.decode("utf-8").replace("<main>", "<main>" +
                    (BANNER if stale is not None else BANNER.replace(
                    '<a href="/utgangen">Utgången testkassa</a> · ', "")), 1)
            if path == "/utgangen":
                page = page.replace("fetch('/api/purchase-plan'", "fetch('/api/utgangen'", 1)
            raw = page.encode("utf-8")
        elif status == "200 OK" and mapped == "/api/purchase-plan":
            data = json.loads(raw)
            data["test_only"] = True
            data["search_links"] = []
            data.pop("catalog", None)
            raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        start_response(status, [(k, str(len(raw)) if k.lower() == "content-length" else v) for k, v in headers])
        return [raw]
    return app

def serve(app, no_browser):
    with make_server("127.0.0.1", 0, app) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"SmartPrice alfatest: {url}", flush=True)
        if not no_browser:
            if not webbrowser.open(url):
                print("Öppna adressen ovan i webbläsaren.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

def manual_ask(prompt):
    while True:
        answer = input(("Välj i testmenyn: " if prompt == "Välj: " else prompt))
        if prompt != "Välj: " or answer.strip() in ("0", "2", "3", "5"):
            return answer
        print("I detta offlinepaket är externa sökningar avstängda. " + MENU)

def manual_run(path, no_browser):
    def say(line):
        print(MENU if line.startswith("1) Visa söklänkar") else line)
    return workflow.run(workflow.Session(path), ask=manual_ask, say=say,
                        serve=lambda s, b: serve(demo_app(s.app()), b),
                        no_browser=no_browser, get_search=lambda: None)

def guided_session(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", name):
        raise ValueError("Listnamn: 1–32 små bokstäver (a–z), siffror, bindestreck eller understreck.")
    local = os.environ.get("LOCALAPPDATA") if os.name == "nt" else None
    home = Path(local) if local else Path.home()
    if not home.is_absolute():
        raise ValueError("Den lokala användarmappen måste vara en absolut sökväg.")
    root = home / ("SmartPricePrivatAlpha" if local else ".smartprice-privat-alpha")
    root.mkdir(exist_ok=True)
    return workflow.Session(root / f"lista-{name}")


def main():
    parser = argparse.ArgumentParser(description="SmartPrice: isolerat offlineprov med påhittade kassor.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--guided", action="store_true", help="öppna en egen sparad inköpslista")
    mode.add_argument("--manual", action="store_true", help="mata själv in testlistan och de två fiktiva kassorna")
    mode.add_argument("--verify", action="store_true", help="kör facit utan att öppna en webbserver")
    parser.add_argument("--no-browser", action="store_true", help="starta bara lokal webbserver")
    parser.add_argument("--session", default="min-lista", help="lokalt namn för inköpslistan")
    args = parser.parse_args()
    if args.guided:
        session = guided_session(args.session)
        print(f"SMARTPRICE PRIVAT ALPHA · Lokal lista: {args.session}", flush=True)
        print("Endast manuell kassagranskning. Inget köps och inget synkas. Ange inga namn eller adresser.")
        return workflow.run(session, no_browser=args.no_browser, allow_catalog=False)
    if args.session != "min-lista":
        parser.error("--session används med --guided")
    print("SMARTPRICE ALFATEST · FIKTIVA BELOPP", flush=True)
    with TemporaryDirectory(prefix="SmartPrice-Fiktivt-") as directory:
        root = Path(directory)
        if args.manual:
            now = datetime.now(timezone.utc).isoformat(timespec="minutes")
            print(f"Använd bara testvärdena i START-HAR.txt. Fiktiv observationstid för detta prov: {now}")
            return manual_run(root / "manuell", args.no_browser)
        data = fixture_data()
        session = setup(root / "jämförelse", data, datetime.now(timezone.utc))
        clock = datetime.now(timezone.utc)
        normal = session.app(clock=lambda: clock)
        stale = check(data, normal, session, clock)
        print("Facit OK: 240 kr mot 250 kr. Utgången 240 kr-rad avvisas; 250 kr finns kvar.", flush=True)
        print("Tomt antal rättades utan omstart. Tre felaktiga kassor avvisade. Återöppning oförändrad. Offertprov 30/30.", flush=True)
        app = demo_app(normal, stale)
        if not args.verify:
            serve(app, args.no_browser)
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, EOFError, ValueError, StopIteration, KeyboardInterrupt) as exc:
        raise SystemExit(f"Alfaprovet avslutades: {exc or type(exc).__name__}")
