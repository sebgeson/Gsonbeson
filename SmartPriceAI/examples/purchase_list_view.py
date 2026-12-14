"""Local read-only view over reviewed shopping-list and cart evidence."""
from pathlib import Path
import json

from examples.import_postnord_two_cart_capture import read_carts
from src.combined_checkout import compare_checkout_options

HTML = """<!doctype html>
<html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SmartPrice AI | Inköpslista</title>
<style>
:root{color-scheme:dark;background:#101827;color:#eef3ff;font:16px/1.5 system-ui}
body{max-width:70rem;margin:auto;padding:clamp(1rem,3vw,2.5rem)}
h1,h2,h3,p{margin:0 0 .65rem}
header{margin-bottom:1.75rem}
.eyebrow{color:#abd2ff;font-weight:650}
.muted{color:#c3d0e1}
.summary,article{background:#1e293b;border:1px solid #53627a;border-radius:12px;padding:1rem}
.summary{margin-bottom:1.5rem}
.options{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,16rem),1fr));gap:.9rem;margin-bottom:1.5rem}
article{min-width:0;overflow-wrap:anywhere}
article.best{border-color:#a1e4c2}
.amount{font-size:1.75rem;font-weight:750}
button{color:#eff6ff;background:#263a54;border:1px solid #8da7c7;border-radius:.5rem;padding:.65rem .9rem;font:inherit}
button:focus-visible{outline:2px solid #a1e4c2;outline-offset:3px}
li{margin-block:.35rem}
[hidden]{display:none}
</style>
<body>
<header><p class="eyebrow">SMARTPRICE AI · PRIVAT ALFA</p><h1>Inköpslista och samfrakt</h1>
<p class="muted">Granskade kassapriser. Vyn hämtar inte nya priser och lägger inga beställningar.</p></header>
<main>
<section class="summary" aria-label="Sammanfattning"><h2 id="status" role="status">Läser kassaunderlagen…</h2>
<p id="scope" class="muted"></p><p id="saving" hidden></p>
<button id="reload" type="button">Läs om underlaget</button></section>
<section id="alternatives" hidden><h2>Kompletta alternativ</h2><div class="options" id="cards"></div></section>
<section id="list" hidden><h2>Artiklar i jämförelsen</h2><ul id="items"></ul><p id="missing" hidden></p></section>
<p id="rejected" class="muted" hidden></p>
</main>
<script>
const status=document.querySelector('#status'), scope=document.querySelector('#scope');
const saving=document.querySelector('#saving'), cards=document.querySelector('#cards');
const items=document.querySelector('#items'), missing=document.querySelector('#missing');
const alternatives=document.querySelector('#alternatives'), list=document.querySelector('#list');
const rejected=document.querySelector('#rejected'), reload=document.querySelector('#reload');
let loading=false;
function node(tag,text){const e=document.createElement(tag);e.textContent=text;return e}
function money(n,currency){return new Intl.NumberFormat('sv-SE',{
  style:'currency',currency,minimumFractionDigits:0,maximumFractionDigits:2
}).format(Number(n))}
function display(data){
  const c=data.currency, toMoney=amount=>money(amount,c);
  const title={
    compared:'Lägsta granskade totalpris',
    tie:'Delat lägsta granskade totalpris',
    only_complete_option:'Enda kompletta alternativet i underlaget',
    incomplete:'Inget komplett pris att jämföra'
  }[data.status];
  status.textContent=title+(data.best_options.length?' · '+toMoney(data.best_options[0].total):'');
  scope.textContent=data.postcode+' · '+data.delivery_method+' · '+c;
  saving.hidden=data.saving_vs_separate_orders==null;
  if(!saving.hidden)saving.textContent=toMoney(data.saving_vs_separate_orders)+' lägre än de granskade separata beställningarna.';
  for(const o of data.options){
    const card=document.createElement('article');
    const best=data.best_options.some(b=>b.kind===o.kind&&b.merchant===o.merchant);
    const heading=o.kind==='separate_orders'?'Separata beställningar':o.merchant+' · gemensam kassa';
    if(best)card.classList.add('best');
    card.append(node('h3',heading));
    const total=node('p',toMoney(o.total));total.className='amount';card.append(total);
    card.append(node('p','Varor: '+toMoney(o.goods)+' · Frakt: '+toMoney(o.shipping)+' · Avgifter: '+toMoney(o.fees)));
    if(best)card.append(node('p',data.status==='only_complete_option'?'Enda kompletta alternativet':'Lägsta granskade totalpris'));
    if(o.observed)card.append(node('p','Observerat: '+new Date(o.observed).toLocaleString('sv-SE')));
    cards.append(card);
  }
  alternatives.hidden=data.options.length===0;
  for(const row of data.separate_orders.items){
    const seen=row.verified_merchants;
    items.append(node('li',row.brand+' '+row.product_id+' × '+row.quantity+' · '+
      (seen===1?'1 granskad butikskassa för separatköp':
       seen?seen+' granskade butikskassor för separatköp':'aktuellt separatpris saknas')));
  }
  list.hidden=false;
  missing.hidden=data.separate_orders.missing_articles.length===0;
  if(!missing.hidden){
    const subtotal=data.separate_orders.verified_subtotal;
    missing.textContent='Separatpris saknas för '+data.separate_orders.missing_articles.join(', ')+'.'+
      (subtotal?' Känd delsumma för övriga artiklar: '+toMoney(subtotal.total)+'.':'');
  }
  rejected.hidden=data.excluded_combined_carts.length===0;
  if(!rejected.hidden){
    const outdated=data.excluded_combined_carts.filter(o=>o.reason==='stale_or_future').length;
    rejected.textContent=data.excluded_combined_carts.length+' gemensamma kassor uteslöts.'+
      (outdated?' '+outdated+' saknade en aktuell observation.':'');
  }
}
async function load(){
  if(loading)return;
  loading=true;
  reload.disabled=true;
  status.textContent='Läser kassaunderlagen…';scope.textContent='';
  saving.hidden=alternatives.hidden=list.hidden=rejected.hidden=true;
  cards.replaceChildren();items.replaceChildren();
  try{
    const response=await fetch('/api/purchase-plan',{cache:'no-store'});
    if(!response.ok)throw Error();
    display(await response.json());
  }catch{status.textContent='Kunde inte läsa kassaunderlaget. Kontrollera filerna och läs om.';}
  finally{loading=false;reload.disabled=false;}
}
reload.addEventListener('click',load);load();
</script></body></html>"""


def _load_json(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError("Expected a regular evidence file")
    with path.open("rb") as f:
        data = f.read(1_048_577)
    if len(data) > 1_048_576:
        raise ValueError("Evidence file too large")
    return json.loads(data)


def application(evidence, *, reviewed_capture=None, clock=None):
    """Serve only fixed local files; the browser cannot pass filesystem paths."""
    paths = tuple(evidence)

    def app(env, start_response):
        path = env.get("PATH_INFO")
        if env.get("REQUEST_METHOD") != "GET":
            status, body = "405 Method Not Allowed", {"error": "method_not_allowed"}
        elif path == "/":
            status, body = "200 OK", HTML
        elif path == "/api/purchase-plan" and env.get("QUERY_STRING"):
            status, body = "400 Bad Request", {"error": "query_not_supported"}
        elif path == "/api/purchase-plan":
            try:
                carts = [] if reviewed_capture is None else read_carts(_load_json(reviewed_capture))
                now = None if clock is None else clock()
                body = compare_checkout_options([_load_json(p) for p in paths], carts, now=now)
                status = "200 OK"
            except (OSError, KeyError, TypeError, ValueError, ArithmeticError):
                status, body = "422 Unprocessable Entity", {"error": "invalid_checkout_evidence"}
        else:
            status, body = "404 Not Found", {"error": "not_found"}

        html = isinstance(body, str)
        response = body.encode("utf-8") if html else json.dumps(
            body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        start_response(status, [
            ("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8"),
            ("Content-Length", str(len(response))), ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
             "style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"),
        ])
        return [response]

    return app
