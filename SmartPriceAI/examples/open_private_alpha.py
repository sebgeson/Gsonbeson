"""Start the offline SmartPrice checkout replay on loopback only."""
import argparse
from pathlib import Path
import sys
import webbrowser
from wsgiref.simple_server import make_server

from examples.web_demo import application


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("SmartPrice behöver Python 3.10 eller senare.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--checkout-evidence", type=Path)
    args = parser.parse_args()
    snapshot = Path(__file__).with_name("s80_alpha_lamps_2026-12-13.json")
    with make_server("127.0.0.1", 0, application(snapshot, checkout_evidence=args.checkout_evidence)) as server:
        url = f"http://127.0.0.1:{server.server_port}/?q=7506"
        print(f"SmartPrice: {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
