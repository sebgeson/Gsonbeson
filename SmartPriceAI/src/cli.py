"""Portable CLI; credentials supplied by the environment."""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from contextlib import closing
from dataclasses import asdict, is_dataclass
from decimal import Decimal
from datetime import date
from providers.http_clients import TinyFishClient, SheetsClient, APIError
from providers.oauth import RefreshTokenProvider
from src.history import History
from src.outbox import Outbox
from src.live import run_hybrid_live

VERSION="0.4.0a1"
ENV=("TINYFISH_API_KEY","SMARTPRICE_SPREADSHEET_ID","GOOGLE_CLIENT_ID","GOOGLE_REFRESH_TOKEN")
def parser():
    p=argparse.ArgumentParser(prog="smartprice")
    p.add_argument("--version",action="version",version=VERSION)
    p.add_argument("--db",default=os.getenv("SMARTPRICE_DB"))
    sub=p.add_subparsers(dest="command",required=True)
    registry=sub.add_parser("registry")
    registry.add_argument("action", choices=["discover", "report"])
    ps=sub.add_parser("provider-sync")
    ps.add_argument("--status",action="store_true")
    s=sub.add_parser("search")
    s.add_argument("query")
    c=sub.add_parser("compare")
    c.add_argument("product_id")
    c.add_argument("urls",nargs="+")
    c.add_argument("--delivery",default="pickup_point")
    c.add_argument("--export",action="store_true")
    i=sub.add_parser("international")
    i.add_argument("product_id")
    i.add_argument("urls",nargs="+")
    i.add_argument("--destination",default="SE")
    i.add_argument("--delivery",default="home")
    i.add_argument("--evidence",required=True)
    i.add_argument("--csv")
    i.add_argument("--export",action="store_true")
    q=sub.add_parser("queue")
    q.add_argument("action",choices=["status","flush"])
    q.add_argument("--international",action="store_true")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--sheets", choices=["domestic", "international", "provider"],
                        help="authenticate and check the selected Google Sheets header")
    purchase = sub.add_parser("review-list", help="compare saved separate orders and explicitly reviewed carts")
    purchase.add_argument("evidence", nargs="+", type=Path, help="one previously reviewed JSON file per article")
    purchase.add_argument("--reviewed-cart", action="append", nargs=10,
                          metavar=("URL", "TIME", "POSTCODE", "DELIVERY", "CURRENCY",
                                   "ITEMS", "GOODS", "SHIPPING", "FEES", "TOTAL"),
                          help="add an explicitly reviewed complete cart, e.g. ITEMS=7506=2,5007=2")
    return p

def encode(v):
    if is_dataclass(v):
        return asdict(v)
    if isinstance(v,(Decimal,date)):
        return str(v)
    raise TypeError("Unsupported output")

def check_sheets(target):
    destination = os.getenv("SMARTPRICE_SPREADSHEET_ID")
    if not destination:
        return {"ok": False, "stage": "spreadsheet_configuration"}
    try:
        token_provider = RefreshTokenProvider.from_env()
    except ValueError:
        return {"ok": False, "stage": "oauth_configuration"}
    try:
        access_token = token_provider()
    except APIError as exc:
        return {"ok": False, "stage": "oauth", "http_status": exc.status}

    if target == "provider":
        from src.provider_sync import ProviderSheets, HEADERS
        try:
            rows = ProviderSheets(destination, lambda: access_token).read_history()
            return {"ok": bool(rows and rows[0] == HEADERS), "header_columns": len(rows[0]) if rows else 0}
        except APIError as exc:
            return {"ok": False, "stage": "sheet_read", "http_status": exc.status}
    if target == "international":
        from providers.http_clients import InternationalSheetsClient
        from src.international_store import HEADERS

        client = InternationalSheetsClient
    else:
        from src.sheets import HEADERS

        client = SheetsClient
    try:
        header = client(destination, lambda: access_token).read_header()
    except APIError as exc:
        return {"ok": False, "stage": "sheet_read", "http_status": exc.status}
    if header != list(HEADERS):
        return {"ok": False, "stage": "header"}
    return {"ok": True, "header_columns": len(HEADERS)}


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        return_code = 0
        if args.command=="registry":
            from src.anchor_registry import main as registry_main
            registry_main([args.action] + (["--db", args.db] if args.db else []))
            return 0
        if args.command=="review-list":
            from src.purchase_plan import plan_checkout_list
            if len(args.evidence) > 50:
                raise ValueError("Too many checkout evidence files")
            documents = []
            for path in args.evidence:
                if not path.is_file():
                    raise ValueError("Expected a checkout evidence file")
                with path.open("rb") as f:
                    data = f.read(1_048_577)
                if len(data) > 1_048_576:
                    raise ValueError("Checkout evidence file is too large")
                documents.append(json.loads(data))
            if args.reviewed_cart:
                from src.combined_checkout import ReviewedCart, compare_checkout_options
                result = compare_checkout_options(documents, [ReviewedCart(*row) for row in args.reviewed_cart])
                return_code = 0 if result["options"] else 2
            else:
                result = plan_checkout_list(documents)
                return_code = 0 if result["status"] == "complete" else 2
        elif args.command=="provider-sync":
            from src.provider_sync import ProviderSheets, sync
            path=Path(args.db).expanduser() if args.db else Path.home()/".smartprice"/"history.db"
            if not path.is_file():
                raise ValueError("Benchmark database not found")
            with closing(sqlite3.connect(path,timeout=60)) as db:
                if args.status:
                    exists=db.execute("SELECT 1 FROM sqlite_master WHERE name=\'provider_sync_log\'").fetchone()
                    result={"log":db.execute("SELECT * FROM provider_sync_log ORDER BY rowid DESC LIMIT 20").fetchall() if exists else []}
                else:
                    destination=os.getenv("SMARTPRICE_SPREADSHEET_ID")
                    result=sync(db,ProviderSheets(destination,RefreshTokenProvider.from_env()),destination)
        elif args.command=="doctor":
            result={"version":VERSION,"python":sys.version.split()[0],
                    "configured":{k:bool(os.getenv(k)) for k in ENV},
                    "network_checked":False}
            if args.sheets:
                check = check_sheets(args.sheets)
                result["sheets"] = {"target": args.sheets, **check}
                result["network_checked"] = check.get("stage") not in (
                    "spreadsheet_configuration", "oauth_configuration",
                )
                return_code = 0 if check["ok"] else 1
        elif args.command=="search":
            result=TinyFishClient().search(args.query)
        elif args.command=="international":
            from src.international_pipeline import run_international
            with open(args.evidence,encoding="utf-8") as f:
                evidence=json.load(f)
            from src.international_store import queue_for
            from providers.http_clients import InternationalSheetsClient
            path=Path(args.db).expanduser() if args.db else Path.home()/".smartprice"/"history.db"
            path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(path,timeout=60)) as db:
                destination=os.getenv("SMARTPRICE_SPREADSHEET_ID")
                queue=queue_for(db,destination) if args.export else None
                result=run_international(TinyFishClient(),args.urls,args.product_id,args.destination,args.delivery,evidence,export_path=args.csv,db=db,queue=queue)
                if queue:
                    sheets=InternationalSheetsClient(destination,RefreshTokenProvider.from_env())
                    result["exported"]=queue.drain(sheets.read_rows,sheets.append_raw)
        else:
            path=Path(args.db).expanduser() if args.db else Path.home()/".smartprice"/"history.db"
            path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(path,timeout=60)) as db:
                destination=os.getenv("SMARTPRICE_SPREADSHEET_ID")
                if args.command=="queue" or args.export:
                    if not destination:
                        raise ValueError("Destination required")
                    if args.command=="queue" and args.international:
                        from src.international_store import queue_for
                        queue=queue_for(db,destination)
                    else:
                        queue=Outbox(db,destination)
                if args.command=="queue" and args.action=="status":
                    result={"pending":db.execute(f"SELECT count(*) FROM {queue.table} WHERE destination=? AND done=0",(destination,)).fetchone()[0]}
                elif args.command=="queue":
                    from providers.http_clients import InternationalSheetsClient
                    client=InternationalSheetsClient if args.international else SheetsClient
                    sheets=client(destination,RefreshTokenProvider.from_env())
                    result={"exported":queue.drain(sheets.read_rows,sheets.append_raw)}
                elif args.export:
                    sheets=SheetsClient(destination,RefreshTokenProvider.from_env())
                    result=run_hybrid_live(History(db),args.urls,args.product_id,sheets=sheets,outbox=queue,delivery_method=args.delivery)
                else:
                    from providers.hybrid import collect_hybrid
                    from providers.tinyfish import normalize
                    from src.engine import rank
                    data=collect_hybrid(TinyFishClient(),args.urls,args.product_id)
                    result={**data,"ranking":rank([normalize(r,args.product_id) for r in data["rows"] if r.get("delivery_method")==args.delivery],args.product_id)}
        print(json.dumps(result,default=encode,ensure_ascii=True))
        return return_code
    except (APIError,ValueError,OSError,sqlite3.Error,RuntimeError,KeyError,TypeError,ArithmeticError) as exc:
        print("SmartPrice failed: "+type(exc).__name__,file=sys.stderr)
        return 1

if __name__=="__main__":
    raise SystemExit(main())
