"""One local entry point: list, exact-article search links, checkout review, comparison."""
import argparse
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import webbrowser
from secrets import token_hex
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit
from wsgiref.simple_server import make_server

from examples.catalog_search import checked_snapshot, discover, search_client
from examples.guided_checkout_review import collect, collect_blocked, read_blocked, read_manual
from examples.manual_basket import DELIVERY_FLAGS, collect_basket, local_json, normalize_basket, save_new, search_links, shops_for
from examples.purchase_list_view import application


class ReviewNeedsConfirmation(ValueError):
    def __init__(self, targets):
        super().__init__("Butiken har underlag med samma observationstid eller underlag som inte kan användas.")
        self.targets = tuple(sorted(targets))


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

    def _active_reviews(self, basket, merchant):
        # Keep a bounded, merchant-specific audit history, including retired records.
        prefix = f"review-{merchant}-"
        filename = re.compile(re.escape(prefix) + r"[A-Za-z0-9_-]+\.json")
        entries, invalid = {}, set()
        count = 0
        for file in self.path.glob(f"{prefix}*.json"):
            if not filename.fullmatch(file.name):
                continue
            count += 1
            if count > 200:
                return {}, set(), count
            try:
                if file.is_symlink():
                    raise ValueError("invalid review filename")
                stored = local_json(file)
                if isinstance(stored, dict) and "format" in stored:
                    if (set(stored) != {"format", "review", "replaces"}
                            or type(stored["format"]) is not int or stored["format"] != 1
                            or not isinstance(stored["replaces"], list)
                            or len(stored["replaces"]) > 200
                            or any(not isinstance(n, str) or not filename.fullmatch(n) or n == file.name
                                   for n in stored["replaces"])):
                        raise ValueError("invalid correction history")
                    record, replaces = stored["review"], stored["replaces"]
                else:
                    record, replaces = stored, ()
                if record.get("merchant") != merchant:
                    raise ValueError("merchant mismatch")
                available = record.get("checkout_available") is True
                if available:
                    cart = read_manual(record, basket=basket, require_available=True)
                    stamp = datetime.fromisoformat(cart.observed)
                else:
                    if replaces:
                        raise ValueError("an unavailable checkout cannot replace saved history")
                    _, stamp = read_blocked(record, basket=basket)
                    cart = None
                entries[file.name] = (stamp, cart, replaces, available)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                invalid.add(file.name)
        retired = {
            previous for timestamp, _, replaces, _ in entries.values() for previous in replaces
            if previous in invalid or (previous in entries and entries[previous][0] == timestamp)
        }
        active = {name: (t, cart, available) for name, (t, cart, _, available) in entries.items()
                  if name not in retired}
        if entries and not active:
            # Corrupt/cyclic history cannot turn an old quote into a verified replacement.
            return {}, set(entries) | invalid, count
        return active, invalid - retired, count

    def save_review(self, record, basket, *, confirmed_targets=()):
        quote = read_manual(record, basket=basket, require_available=True)
        merchant = urlsplit(quote.source_url).hostname.removeprefix("www.")
        active, invalid, count = self._active_reviews(basket, merchant)
        if count >= 200:
            raise ValueError("För många sparade kassor för butiken. Skapa en separat lista innan du sparar fler.")
        stamp = datetime.fromisoformat(quote.observed)
        same_time = {name: (cart, available) for name, (t, cart, available) in active.items()
                     if t == stamp}
        conflict = any(not available or previous != quote for previous, available in same_time.values())
        targets = tuple(sorted(invalid | (set(same_time) if conflict else set())))
        if targets != tuple(confirmed_targets):
            raise ReviewNeedsConfirmation(targets)
        if not targets and same_time:
            return  # Reconfirming an identical quote is not a second transaction.
        self._append_review(merchant, record, targets)

    def record_unavailable(self, record, basket):
        merchant, stamp = read_blocked(record, basket=basket)
        active, _, count = self._active_reviews(basket, merchant)
        if any(t == stamp and not available for t, _, available in active.values()):
            return
        if count >= 200:
            raise ValueError("För många sparade kassor för butiken. Skapa en separat lista innan du sparar fler.")
        # Negative observations never remove existing evidence. At an equal
        # timestamp they take precedence until explicitly superseded.
        self._append_review(merchant, record, ())

    def _append_review(self, merchant, record, targets):
        name = f"review-{merchant}-{token_hex(8)}.json"
        save_new(self.path / name, {"format": 1, "review": record, "replaces": list(targets)})

    def reviewed(self, basket):
        carts, reasons = [], {}
        for merchant in shops_for(basket):
            active, invalid, count = self._active_reviews(basket, merchant)
            if count > 200:
                reasons[merchant] = "too_many_saved_reviews"
            elif invalid:
                reasons[merchant] = "invalid_manual_capture"
            elif active:
                latest = max(t for t, _, _ in active.values())
                matching = [(c, available) for timestamp, c, available in active.values() if timestamp == latest]
                if any(not available for _, available in matching):
                    reasons[merchant] = "checkout_not_purchasable"
                elif len(quotes := {c for c, _ in matching}) == 1:
                    carts.extend(quotes)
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
        say(f"1) Visa söklänkar  2) Spara granskad kassa  3) Visa jämförelse{catalog_choice}  5) Markera kassa som spärrad  0) Avsluta")
        option = ask("Välj: ").strip()
        if option == "0":
            return 0
        if option == "1":
            say("Söklänkar är ledtrådar, inte verifierade priser. Inget skickas förrän du öppnar en länk.")
            for row in search_links(basket):
                say(f"{row['merchant']} · {row['brand']} {row['article']}: {row['url']}")
        elif option == "2":
            try:
                record = collect(ask, basket=basket, allow_unavailable=True)
                if record["checkout_available"] is False:
                    session.record_unavailable(record, basket)
                    say("Kassan gick inte att bekräfta som köpbar. Beskedet sparades, men inget pris från den observationen rankas.")
                    continue
                try:
                    session.save_review(record, basket)
                except ReviewNeedsConfirmation as exc:
                    if not exc.targets or ask(
                            f"{exc} Lägg det tidigare underlaget åt sidan och spara den nya kassan? "
                            "(ja/nej): ").strip().lower() != "ja":
                        raise ValueError("Tidigare underlag lämnades oförändrat.") from None
                    session.save_review(record, basket, confirmed_targets=exc.targets)
                    say("Tidigare underlag finns kvar i historiken men räknas inte längre.")
            except ValueError as exc:
                say(f"Kassan sparades inte: {exc}")
            else:
                say("Kassa sparad som manuellt granskad. Ingen beställning skickades.")
        elif option == "5":
            try:
                session.record_unavailable(collect_blocked(ask, basket=basket), basket)
            except ValueError as exc:
                say(f"Spärren sparades inte: {exc}")
            else:
                say("Spärr sparad utan kassabelopp. Om spärren är det senaste beskedet döljs butikens tidigare pris.")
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
            say("Välj 0, 1, 2, 3, 4 eller 5." if allow_catalog else "Välj 0, 1, 2, 3 eller 5.")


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
