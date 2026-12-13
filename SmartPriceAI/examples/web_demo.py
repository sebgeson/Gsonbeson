"""Run from SmartPriceAI: python -m examples.web_demo offers.json."""
import json
import sys
from pathlib import Path
from wsgiref.simple_server import make_server
from src.web_api import create_app

HTML = """<!doctype html><html lang="sv"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartPrice AI</title><style>
body{font:16px system-ui;background:#101827;color:#eef3ff;margin:auto;max-width:900px;padding:24px}form{display:flex;flex-wrap:wrap;gap:12px}input,select,button{font:inherit;padding:12px;border-radius:8px}article{background:#1e293b;padding:16px;margin:12px 0;border-radius:12px}a{color:#9ed5ff}
</style><h1>SmartPrice AI</h1><p>Priser från en lokal ögonblicksbild. Kontrollera alltid datum och villkor hos butiken.</p><form><input name="q" placeholder="Artikelnummer" aria-label="Artikelnummer"><select name="currency" aria-label="Valuta"><option>SEK</option><option>EUR</option><option>NOK</option></select><button>Sök</button></form><p id="status" role="status"></p><main></main><section id="checkout-details" hidden><h2>Butiker som inte rankas</h2><ul></ul></section><script>
const form=document.querySelector('form'), main=document.querySelector('main'), statusEl=document.querySelector('#status');

const details=document.querySelector('#checkout-details'), reasons=details.querySelector('ul');
const reasonText=Object.freeze({
  fetch_blocked:'Butiken blockerade hämtningen.',
  fetch_failed:'Kassan kunde inte läsas.',
  unapproved_source:'Källan ingår inte i testet.',
  basket_or_product_mismatch:'Artikeln, antalet eller leveransen matchar inte testet.',
  settlement_currency_unconfirmed_or_mismatch:'Betalvalutan avviker eller är inte bekräftad.',
  pack_quantity_unconfirmed_or_mismatch:'Det fysiska antalet i förpackningen stämmer inte eller är okänt.',
  checkout_not_reviewed:'Kassaunderlaget är ännu inte granskat.',
  stock_unconfirmed:'Lagersaldot är inte bekräftat.',
  minimum_order_unknown_or_exceeds_quantity:'Butikens minsta beställningsantal är för högt eller okänt.',
  basket_below_minimum_goods_total:'Varuvärdet når inte butikens minsta orderbelopp.',
  basket_minimum_unconfirmed:'Butikens minsta orderbelopp är inte verifierat.',
  vat_unconfirmed:'Moms i priset har inte bekräftats.',
  stale_or_future:'Priset är inte aktuellt.',
  timestamp_unconfirmed:'Priset saknar en bekräftad tidpunkt.',
  subtotal_does_not_match_checkout:'Varor, frakt och avgifter summerar inte till kassapriset.',
  price_shipping_or_fees_unconfirmed:'Pris, frakt eller avgifter saknas.'
});
function showChecks(outcomes){
  reasons.replaceChildren();
  for(const entry of outcomes||[]){
    if(entry.status==='verified_checkout')continue;
    const li=document.createElement('li');
    const label=Object.hasOwn(reasonText,entry.status)?reasonText[entry.status]:'Kassaunderlaget kunde inte verifieras.';
    li.textContent=(entry.merchant||'Okänd butik')+': '+label;
    reasons.append(li);
  }
  details.hidden=!reasons.children.length;
}
function addOffer(o, preliminary){
  const a=document.createElement('article');
  a.textContent=o.product_id+' — '+(preliminary
    ? 'Varupris '+o.price+' '+o.currency+(o.preliminary_reason==='pack_quantity_unconfirmed_or_mismatch'
      ? ' per beställningsenhet. Fysiskt antal och jämförbart totalpris är inte bekräftade.'
      : ' per enhet. Totalpris okänt.')
    : o.total+' '+o.currency+(o.quantity ? ' för '+o.quantity+' st' : ''));
  if(o.quantity && o.shipping!=null){const shipping=document.createElement('p');shipping.textContent='Frakt: '+o.shipping+' '+o.currency+' ('+[o.delivery_method,o.postcode].filter(Boolean).join(', ')+')';a.append(shipping)}
  if(o.observed){const time=document.createElement('p');time.textContent='Observerat: '+o.observed;a.append(time)}
  if(o.stock==='in_stock'){const stock=document.createElement('p');stock.textContent='I lager vid observationen';a.append(stock)}
  try{
    const u=new URL(o.source_url);
    if(u.protocol==='https:'||u.protocol==='http:'){
      const link=document.createElement('a');link.href=u.href;link.textContent='Visa källa ('+u.hostname+')';
      link.rel='noopener noreferrer';a.append(link);
    }
  }catch{}
  main.append(a);
}
form.addEventListener('submit',async e=>{
  e.preventDefault();main.replaceChildren();showChecks([]);statusEl.textContent='Söker…';
  try{
    const r=await fetch('/api/offers?'+new URLSearchParams(new FormData(form)));
    if(!r.ok)throw Error();
    const data=await r.json();
    switch(data.checkout_status){
      case 'insufficient_verified_merchants':
        statusEl.textContent='Ingen ranking: färre än två jämförbara, granskade kassapriser.';break;
      case 'no_matching_checkout':
        statusEl.textContent='Inget kassaunderlag matchar artikeln, valutan eller leveransen du sökte.';break;
      case 'tie':
        statusEl.textContent='Delat lägsta totalpris bland de granskade kassorna.';break;
      case 'compared':
        statusEl.textContent=data.offers.length+' jämförbara kassapriser, lägst totalpris först.';break;
      default:
        statusEl.textContent=data.offers.length+' verifierade totalpriser, '+data.preliminary.length+' med okänt totalpris';
    }
    showChecks(data.checkout_outcomes);
    for(const o of data.offers)addOffer(o,false);
    for(const o of data.preliminary)addOffer(o,true);
  }catch{statusEl.textContent='Kunde inte hämta erbjudanden'}
});
const initialQuery=new URLSearchParams(location.search).get('q');
if(initialQuery){form.elements.q.value=initialQuery;form.requestSubmit()}
</script></html>"""

def application(path, *, checkout_evidence=None):
    def load():
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    def load_checkout_report():
        from src.checkout_validation import report
        with checkout_evidence.open(encoding="utf-8") as handle:
            evidence = json.load(handle)
        return report(evidence["case"], evidence["observations"])
    api=create_app(load, load_checkout_report=load_checkout_report if checkout_evidence is not None else None)
    def app(env,start):
        if env.get("PATH_INFO")=="/" and env.get("REQUEST_METHOD")=="GET":
            html = HTML
            if checkout_evidence is not None:
                html = html.replace("Priser från en lokal ögonblicksbild. Kontrollera alltid datum och villkor hos butiken.",
                                    "Priser från inlästa och granskade kassaunderlag. Inga butikssidor hämtas automatiskt.")
            data=html.encode("utf-8")
            start("200 OK",[("Content-Type","text/html; charset=utf-8"),("Content-Length",str(len(data)))])
            return [data]
        return api(env,start)
    return app

if __name__=="__main__":
    with make_server("127.0.0.1",8080,application(Path(sys.argv[1]))) as server:
        server.serve_forever()
