"""One local entry point: list, exact-article search links, checkout review, comparison."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import webbrowser
from secrets import token_hex
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from wsgiref.simple_server import make_server

from examples.catalog_search import checked_snapshot, discover, search_client
from examples.guided_checkout_review import collect, read_manual
from examples.manual_basket import DELIVERY_FLAGS, collect_basket, local_json, normalize_basket, save_new, search_links, shops_for
from examples.purchase_list_view import application


class Session:
    def __init__(self, path):
        self.path = Path(path)
        self.basket_path = self.path / "inkopslista.json"
        self.catalog_path = self.path / "katalog.json"

    def read(self):
        return normalize_basket(local_json(self.basket_path))

    def start(self, basket):
        basket = normalize_basket(basket)
        self.path.mkdir(exist_ok=True)
        save_new(self.basket_path, basket)

    def save_review(self, record, basket):
        quote = read_manual(record, basket=basket)
        merchant = urlsplit(quote.source_url).hostname.removeprefix("www.")
        # Each review is immutable; only the newest files take part in the comparison.
        name = f"review-{merchant}-{token_hex(8)}.json"
        save_new(self.path / name, record)

    def reviewed(self, basket):
        carts, reasons = [], {}
        for merchant in shops_for(basket):
            # A bounded scan prevents an evidence directory from flooding the app.
            paths = []
            for file in self.path.glob(f"review-{merchant}-*.json"):
                paths.append(file)
                if len(paths) > 200:
                    break
            if len(paths) > 200:
                reasons[merchant] = "too_many_saved_reviews"
                continue
            valid, invalid = [], False
            for file in sorted(paths):
                try:
                    if file.is_symlink():
                        raise ValueError("linked evidence")
                    record = local_json(file)
                    if record.get("merchant") != merchant:
                        raise ValueError("merchant mismatch")
                    candidate = read_manual(record, basket=basket)
                    valid.append((datetime.fromisoformat(candidate.observed), candidate))
                except (OSError, ValueError, TypeError, KeyError, AttributeError):
                    invalid = True
            if invalid:
                # Fail closed for this merchant without hiding other qualified checkouts.
                reasons[merchant] = "invalid_manual_capture"
            elif valid:
                latest = max(t for t, _ in valid)
                matching = {c for timestamp, c in valid if timestamp == latest}
                if len(matching) == 1:
                    carts.extend(matching)
                else:
                    reasons[merchant] = "conflicting_manual_captures"
            else:
                reasons[merchant] = "capture_missing"
        return carts, reasons

    def search_catalog(self, basket, *, search=None, clock=None):
        data = discover(basket, search, clock=clock)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path,
                                prefix="katalog-", suffix=".tmp", delete=False) as file:
            staging = Path(file.name)
        try:
            staging.write_text(json.dumps(data, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
            staging.replace(self.catalog_path)
        finally:
            staging.unlink(missing_ok=True)
        return data

    def read_catalog(self, basket, now):
        if not self.catalog_path.exists():
            return {"state": "not_run", "rows": []}
        try:
            if self.catalog_path.is_symlink():
                raise ValueError("linked catalog")
            return checked_snapshot(local_json(self.catalog_path), basket, now=now or datetime.now(timezone.utc))
        except (OSError, ValueError, TypeError, KeyError):
            return {"state": "invalid", "rows": []}

    def app(self, *, clock=None):
        return application([], basket_file=self.basket_path, read_session_reviews=self.reviewed,
                           read_session_catalog=self.read_catalog, clock=clock)


def _serve(session, no_browser):
    with make_server("127.0.0.1", 0, session.app()) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"SmartPrice: {url}", flush=True)
        if not no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def run(session, ask=input, say=print, *, serve=_serve, no_browser=False, get_search=search_client, allow_catalog=True):
    if not session.basket_path.exists():
        while True:
            mode = ask("Leverans: 1) Bemannat PostNord-ombud  2) PostNord hemleverans: ").strip()
            if mode in ("1", "2"):
                break
            say("Välj 1 eller 2.")
        delivery = DELIVERY_FLAGS["home" if mode == "2" else "pickup"]
        session.start(collect_basket(ask, delivery=delivery, say=say))
        say("Inköpslista sparad. Ingen butik kontaktades.")
    while True:
        basket = session.read()
        catalog_choice = "  4) Sök katalogen med TinySearch" if allow_catalog else ""
        say(f"1) Visa söklänkar  2) Spara granskad kassa  3) Visa jämförelse{catalog_choice}  0) Avsluta")
        option = ask("Välj: ").strip()
        if option == "0":
            return 0
        if option == "1":
            say("Söklänkar är ledtrådar, inte verifierade priser. Inget skickas förrän du öppnar en länk.")
            for row in search_links(basket):
                say(f"{row['merchant']} · {row['brand']} {row['article']}: {row['url']}")
        elif option == "2":
            try:
                session.save_review(collect(ask, basket=basket), basket)
            except ValueError as exc:
                say(f"Kassan sparades inte: {exc}")
            else:
                say("Kassa sparad som manuellt granskad. Ingen beställning skickades.")
        elif option == "4" and allow_catalog:
            say("TinySearch får bara butik, märke och artikelnummer. Katalogträffar sparas separat.")
            result = session.search_catalog(basket, search=get_search())
            rows = result["rows"]
            if all(row["status"] == "not_configured" for row in rows):
                say("TinySearch är inte konfigurerat. Använd söklänkarna eller ställ in TINYFISH_API_KEY.")
            else:
                count = sum(len(row["hits"]) for row in rows)
                say(f"{count} möjliga katalogträffar sparade. Se dem under Visa jämförelse.")
        elif option == "3":
            serve(session, no_browser)
            return 0
        else:
            say("Välj 0, 1, 2, 3 eller 4." if allow_catalog else "Välj 0, 1, 2 eller 3.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory for one local list and its checkout history")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--links-json", action="store_true", help="print search links, never open them")
    mode.add_argument("--catalog-search", action="store_true", help="explicitly run TinySearch on an existing list")
    mode.add_argument("--view", action="store_true", help="open read-only comparison for an existing list")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    session = Session(args.directory)
    try:
        if args.links_json:
            print(json.dumps(search_links(session.read()), ensure_ascii=True, indent=2))
        elif args.catalog_search:
            result = session.search_catalog(session.read(), search=search_client())
            print(json.dumps(result, ensure_ascii=True, indent=2))
            return 0 if all(row["status"] in ("found", "no_match") for row in result["rows"]) else 2
        elif args.view:
            session.read()
            _serve(session, args.no_browser)
        else:
            return run(session, no_browser=args.no_browser)
    except (OSError, ValueError, TypeError, EOFError, KeyboardInterrupt) as exc:
        reason = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else (
            "Kunde inte läsa eller spara sessionen. Ingen tidigare fil skrevs över.")
        parser.exit(1, reason + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
