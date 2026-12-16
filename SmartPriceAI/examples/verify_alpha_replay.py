"""One-shot offline acceptance check. It cannot certify live checkout collection."""
import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile

from examples.import_postnord_two_cart_capture import read_capture
from examples.purchase_list_view import application

_FIXTURES = {
    "synthetic/two-cart.json": "a70c0d535267011ad683bacef0c48c89968f6cf2032bd0fc8aee4c55f831043d",
    "synthetic/article-a.json": "93ad302bc87fd926da7cdec742675d609f4caac5396849a86ad1dfa846c7a214",
    "synthetic/article-b.json": "b75f0880760f3a5189810546613e6ffadee9edd57e89e3f2c31cd4eb9324b698",
}
_WHEN = datetime.fromisoformat("2031-12-14T01:53:00+00:00")


def _fixtures(folder):
    files = [Path(folder) / name for name in _FIXTURES]
    for path, digest in zip(files, _FIXTURES.values()):
        if not path.is_file():
            raise ValueError("fixture_missing")
        with path.open("rb") as f:
            data = f.read(1_048_577)
        # Git clients may change LF to CRLF on checkout. Bind logical bytes, not EOL.
        if len(data) > 1_048_576 or hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != digest:
            raise ValueError("fixture_integrity_mismatch")
    return files


def _response(paths, capture, now, *, method="GET", query=""):
    app = application(paths, reviewed_capture=capture, clock=lambda: now, legacy_postcode="12345")
    response = {}
    def start_response(status, headers):
        response.update(status=int(status.split()[0]), headers=dict(headers))
    payload = b"".join(app({"REQUEST_METHOD": method, "PATH_INFO": "/api/purchase-plan",
                            "QUERY_STRING": query}, start_response))
    return response["status"], response["headers"], json.loads(payload)


def _totals(result):
    return [row["total"] for row in result.get("options", ())]


def _coverage(result):
    return {r["merchant"]: r["status"] for r in result.get("capture_coverage", {}).get("merchants", ())}


def run(folder):
    report = {"mode": "offline_replay", "test_only": True, "live_collection": "not_tested",
              "production_sync": "not_tested", "checks": []}
    checks = report["checks"]

    def add(name, passed, **details):
        checks.append({"check": name, "pass": bool(passed), **details})

    try:
        cap, *paths = _fixtures(folder)
        raw = json.loads(cap.read_bytes())
    except (OSError, ValueError):
        add("reference_integrity", False)
        report["status"] = "fail"
        return report
    add("reference_integrity", True)

    try:
        with tempfile.TemporaryDirectory(prefix="smartprice-replay-") as scratch:
            def fixture(name, data):
                p = Path(scratch) / name
                p.write_text(json.dumps(data), encoding="utf-8")
                return p

            code, headers, fresh = _response(paths, cap, _WHEN)
            add("complete_reference", code == 200 and _totals(fresh) == ["165.00","183.00","210.00"]
                and fresh.get("saving_vs_separate_orders") == "45.00"
                and fresh.get("capture_coverage", {}).get("complete") is True
                and headers.get("Cache-Control") == "no-store",
                amounts=_totals(fresh))

            failure = {"url": raw[1]["url"], "failure": "shipping_unconfirmed"}
            code, _, partial = _response(paths, fixture("partial.json", [raw[0], failure]), _WHEN)
            add("missing_shipping", code == 200 and _totals(partial) == ["165.00","210.00"]
                and partial.get("capture_coverage", {}).get("complete") is False
                and _coverage(partial).get("oljemagasinet.se") == "shipping_unconfirmed",
                coverage=_coverage(partial))

            code, _, missing = _response(paths, fixture("missing.json", []), _WHEN)
            add("missing_both_carts", code == 200 and _totals(missing) == ["210.00"]
                and missing.get("status") == "only_complete_option"
                and missing.get("saving_vs_separate_orders") is None
                and list(_coverage(missing).values()) == ["capture_missing", "capture_missing"],
                coverage=_coverage(missing))

            code, _, stale = _response(paths, cap, datetime.fromisoformat("2031-12-15T01:53:00+00:00"))
            add("expired_reference", code == 200 and not _totals(stale)
                and stale.get("best_options") == [] and stale.get("recheck_after_ms") is None
                and list(_coverage(stale).values()) == ["stale_or_future", "stale_or_future"],
                coverage=_coverage(stale))

            tampered = deepcopy(raw)
            tampered[1]["total"] = "184 kr"
            code, _, invalid = _response(paths, fixture("invalid.json", tampered), _WHEN)
            add("inconsistent_total_rejected", code == 422 and invalid == {"error": "invalid_checkout_evidence"})

            try:
                read_capture([raw[0], failure], expected_postcode="12345")
            except ValueError:
                add("strict_import_refuses_partial", True)
            else:
                add("strict_import_refuses_partial", False)

            write_code, _, _ = _response(paths, cap, _WHEN, method="POST")
            path_code, _, _ = _response(paths, cap, _WHEN, query="file=other.json")
            add("read_only_api", (write_code, path_code) == (405, 400),
                write_status=write_code, override_status=path_code)
    except (OSError, TypeError, KeyError, ValueError, ArithmeticError):
        # Never echo exception strings or local paths to the artifact/log.
        add("replay_execution", False)
    report["status"] = "pass" if all(c["pass"] for c in checks) else "fail"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable report on stdout")
    args = parser.parse_args(argv)
    report = run(Path(__file__).resolve().parent)
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for item in report["checks"]:
            print(("OK   " if item["pass"] else "FEL  ") + item["check"])
        count = sum(item["pass"] for item in report["checks"])
        print(f"Offlineprov: {count}/{len(report['checks'])} OK. Butikshamtning och produktionssynk ej testade.")
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
