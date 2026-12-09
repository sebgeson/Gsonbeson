"""Run from SmartPriceAI: python -m examples.web_demo offers.json."""
import json
import sys
from pathlib import Path
from wsgiref.simple_server import make_server
from src.web_api import create_app

HTML = """<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartPrice AI</title><style>
body{font:16px system-ui;background:#101827;color:#eef3ff;margin:auto;max-width:900px;padding:24px}form{display:flex;flex-wrap:wrap;gap:12px}input,select,button{font:inherit;padding:12px;border-radius:8px}article{background:#1e293b;padding:16px;margin:12px 0;border-radius:12px}a{color:#9ed5ff}
</style><h1>SmartPrice AI</h1><p>Verifierade erbjudanden från lokal datakälla</p><form><input name="q" placeholder="Artikelnummer" aria-label="Artikelnummer"><select name="currency" aria-label="Valuta"><option>SEK</option><option>EUR</option><option>NOK</option></select><button>Sök</button></form><p id="status" role="status"></p><main></main><script>
const form=document.querySelector('form'), main=document.querySelector('main'), statusEl=document.querySelector('#status');
form.addEventListener('submit',async e=>{e.preventDefault();main.replaceChildren();statusEl.textContent='Söker…';try{const r=await fetch('/api/offers?'+new URLSearchParams(new FormData(form)));if(!r.ok)throw Error();const data=await r.json();statusEl.textContent=data.offers.length+' verifierade erbjudanden';for(const o of data.offers){const a=document.createElement('article');a.textContent=o.product_id+' — '+o.total+' '+o.currency;try{const u=new URL(o.source_url);if(u.protocol==='https:'||u.protocol==='http:'){const link=document.createElement('a');link.href=u.href;link.textContent=' Visa källa';link.rel='noopener noreferrer';a.append(link)}}catch{}main.append(a)}}catch{statusEl.textContent='Kunde inte hämta erbjudanden'}});
</script></html>"""

def application(path):
    def load():
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    api=create_app(load)
    def app(env,start):
        if env.get("PATH_INFO")=="/" and env.get("REQUEST_METHOD")=="GET":
            data=HTML.encode("utf-8")
            start("200 OK",[("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(data)))])
            return [data]
        return api(env,start)
    return app

if __name__=="__main__":
    with make_server("127.0.0.1",8080,application(Path(sys.argv[1]))) as server:
        server.serve_forever()
