"""Summarize a saved read-only TinyFetch response. Never construct a checkout quote."""
import argparse
import json
from pathlib import Path
import re

from examples.import_postnord_two_cart_capture import _MEKANIKA, _OLJEMAGASINET

_PRODUCTS = {
    "https://www.mekanika.se/produkt/glodlampa-p21w/gl-7506": ("mekanika.se", "7506", r"\bGL-7506\b"),
    "https://www.mekanika.se/produkt/glodlampa-r5w/gl-5007": ("mekanika.se", "5007", r"\bGL-5007\b"),
    "https://www.oljemagasinet.se/produkt/osram-original-p21w-2-pack":
        ("oljemagasinet.se", "7506", r"\b(?:7506-02B|7506-2BL)\b"),
    "https://www.oljemagasinet.se/produkt/osram-original-r5w-2-pack":
        ("oljemagasinet.se", "5007", r"\b5007-2BL\b"),
}
_CHECKOUTS = {_MEKANIKA: "mekanika.se", _OLJEMAGASINET: "oljemagasinet.se"}
_EMPTY = re.compile(r"(?im)^[ \t]*(?:din )?varukorg(?:en)? är tom[.!]?[ \t]*$")
_ERRORS = {
    "bot_blocked": "access_blocked",
    "timeout": "capture_timeout",
    "request_timeout": "capture_timeout",
}


def summarize(raw):
    """Emit only known identifiers and reasons, not page bodies or merchant totals."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid TinyFetch response")
    found = {}
    for kind in ("results", "errors"):
        rows = raw.get(kind, [])
        if not isinstance(rows, list) or len(rows) > 6:
            raise ValueError("Invalid TinyFetch result list")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Invalid TinyFetch row")
            url = row.get("url")
            if not isinstance(url, str) or (url not in _PRODUCTS and url not in _CHECKOUTS) or url in found:
                raise ValueError("Unexpected or duplicate requested URL")
            found[url] = kind, row

    def flag(url, identifier=None):
        kind, data = found.get(url, (None, {}))
        if kind is None:
            return "capture_missing"
        if kind == "errors":
            reason = data.get("error")
            return _ERRORS.get(reason, "checkout_unavailable") if isinstance(reason, str) else "checkout_unavailable"
        if data.get("final_url") != url:
            return "checkout_unavailable"
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            return "checkout_unavailable"
        if identifier is not None:
            return "public_product_found" if re.search(identifier, text, re.I) else "product_unconfirmed"
        # This is read-only page retrieval, not a verified cart flow, even if a number is visible.
        return "empty_cart" if _EMPTY.search(text) else "checkout_unconfirmed"

    products = [{"merchant": merchant, "article": article, "status": flag(url, pattern)}
                for url, (merchant, article, pattern) in _PRODUCTS.items()]
    reasons = {url: flag(url) for url in _CHECKOUTS}
    return {
        "mode": "tinyfetch_read_only", "verified_checkouts": 0, "can_rank": False,
        "products": products,
        "checkouts": [{"merchant": _CHECKOUTS[url], "status": reason} for url, reason in reasons.items()],
        "failure_markers": [{"url": url, "failure": reason}
                            for url, reason in reasons.items() if reason != "capture_missing"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("response", type=Path)
    parser.add_argument("--failure-markers", action="store_true", help="print only typed importer input")
    args = parser.parse_args(argv)
    try:
        if not args.response.is_file():
            raise ValueError("Expected a file")
        with args.response.open("rb") as f:
            data = f.read(1_048_577)
        if len(data) > 1_048_576:
            raise ValueError("Oversized response")
        r = summarize(json.loads(data))
        print(json.dumps(r["failure_markers"] if args.failure_markers else r, ensure_ascii=True, indent=2))
    except (OSError, ValueError, TypeError):
        parser.exit(1, "Could not read the known TinyFetch response.\n")
    # Always incomplete as a checkout audit, even when both product pages are readable.
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
