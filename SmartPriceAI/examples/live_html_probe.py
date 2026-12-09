"""Run manually from SmartPriceAI: python -m examples.live_html_probe."""
import json
from urllib.parse import urlsplit
from src.raw_html import read_html
from src.automatic_offer_parser import parse

CASES=[
("https://www.wago.com/global/installation-terminal-blocks-and-connectors/splicing-connector-with-levers/p/221-413","221-413"),
("https://kruff.se/en/products/heating-components/cables-accessories/connection-clamps/connector-wago-221-413-50-pcs","221-413"),
("https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/","Zero 2 W"),
("https://www.makita.co.nz/products/model/DDF484Z","DDF484Z"),
("https://www.ngk.com/ngk-6962-bkr6e-v-power-spark-plug","BKR6E"),
]
def main():
    for url,product_id in CASES:
        result={"url":url,"product_id_expected":product_id}
        try:
            html=read_html(url,allowed_hosts=[urlsplit(url).hostname])
            result["bytes"]=len(html.encode())
            result["parsed"]=parse({"text":html},{"product_id":product_id})
            result["status"]="parsed"
        except (OSError,ValueError) as exc:
            result.update(status="blocked_or_failed",error_type=type(exc).__name__,http_status=getattr(exc,"code",None),stage=getattr(exc,"probe_stage",None))
        print(json.dumps(result,ensure_ascii=True),flush=True)
if __name__=="__main__":
    main()
