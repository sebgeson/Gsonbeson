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
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--checkout-evidence", type=Path)
    modes.add_argument("--purchase-list", nargs="+", type=Path,
                       help="open a read-only list of separate-order evidence files")
    parser.add_argument("--reviewed-capture", type=Path,
                        help="include the explicitly reviewed two-cart PostNord capture in the purchase list")
    args = parser.parse_args()
    if args.reviewed_capture and not args.purchase_list:
        parser.error("--reviewed-capture requires --purchase-list")
    snapshot = Path(__file__).with_name("s80_alpha_lamps_2026-12-13.json")
    if args.purchase_list:
        from examples.purchase_list_view import application as list_application
        if len(args.purchase_list) > 50:
            parser.error("--purchase-list accepts at most 50 evidence files")
        app = list_application(args.purchase_list, reviewed_capture=args.reviewed_capture)
        path = "/"
    else:
        app = application(snapshot, checkout_evidence=args.checkout_evidence)
        path = "/?q=7506"
    with make_server("127.0.0.1", 0, app) as server:
        url = f"http://127.0.0.1:{server.server_port}{path}"
        print(f"SmartPrice: {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
