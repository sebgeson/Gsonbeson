"""Local read-only view over reviewed shopping-list and cart evidence."""
from datetime import datetime
from math import ceil
from pathlib import Path
import json
from urllib.parse import urlsplit

from examples.guided_checkout_review import read_manual
from examples.manual_basket import basket_cases, normalize_basket, search_links, shops_for
from examples.import_postnord_two_cart_capture import capture_report, read_capture
from src.combined_checkout import compare_checkout_options
from examples.quote_test_view import application as quote_test_application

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
a{color:#abd2ff;overflow-wrap:anywhere}
[hidden]{display:none}
</style>
<body>
<header><p class="eyebrow">SMARTPRICE AI · PRIVAT ALFA</p><h1>Inköpslista och samfrakt</h1>
<p class="muted">Granskade kassapriser. Vyn hämtar inte nya priser och lägger inga beställningar.</p>
<a href="/offertprov">Visa offertprov (lokalt test)</a></header>
<main>
<section class="summary" aria-label="Sammanfattning"><h2 id="status" role="status">Läser kassaunderlagen…</h2>
<p id="scope" class="muted"></p><p id="freshness" class="muted" hidden></p><p id="saving" hidden></p>
<button id="reload" type="button">Läs om underlaget</button></section>
<section id="alternatives" hidden><h2>Kompletta alternativ</h2><div class="options" id="cards"></div></section>
<section id="list" hidden><h2>Artiklar i jämförelsen</h2><ul id="items"></ul><p id="missing" hidden></p></section>
<section id="catalog" hidden><h2>Katalogträffar</h2>
<p class="muted" id="catalog-state"></p><ul id="catalog-rows"></ul></section>
<details id="search" hidden><summary>Söklänkar för artiklarna</summary>
<p class="muted">Länkarna öppnar en extern sökning på märke och artikelnummer. De är inte verifierade priser.</p>
<ul id="search-links"></ul></details>
<section id="rejected" hidden><h2>Underlag för samfrakt</h2>
<p id="coverage" class="muted"></p><ul id="stores"></ul></section>
</main>
<script>
const status=document.querySelector('#status'), scope=document.querySelector('#scope');
const freshness=document.querySelector('#freshness');
const saving=document.querySelector('#saving'), cards=document.querySelector('#cards');
const items=document.querySelector('#items'), missing=document.querySelector('#missing');
const alternatives=document.querySelector('#alternatives'), list=document.querySelector('#list');
const rejected=document.querySelector('#rejected'), reload=document.querySelector('#reload');
const coverage=document.querySelector('#coverage'), stores=document.querySelector('#stores');
const search=document.querySelector('#search'), links=document.querySelector('#search-links');
const catalog=document.querySelector('#catalog'), catalogState=document.querySelector('#catalog-state');
const catalogRows=document.querySelector('#catalog-rows');
let loading=false, freshnessTimer=null;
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
  const old=data.excluded_combined_carts.some(o=>o.reason==='stale_or_future')||
    data.separate_orders.items.some(r=>r.outcomes?.some(o=>o.status==='stale_or_future'));
  freshness.hidden=!data.next_recheck_at&&!old;
  freshness.textContent=data.next_recheck_at?
    'Underlaget kontrolleras igen när nästa observation löper ut: '+
      new Date(data.next_recheck_at).toLocaleString('sv-SE')+'.':
    old?'Inga aktuella kassapriser kvar. Läs in nya granskade kassaunderlag.':'';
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
    if(o.evidence_origin==='manual_checkout_review')card.append(node('p','Manuellt granskat kassaunderlag'));
    if(o.evidence_origin==='reviewed_browser_capture')card.append(node('p','Sparad och granskad webbläsarkassa'));
    if(o.observed)card.append(node('p','Observerat: '+new Date(o.observed).toLocaleString('sv-SE')));
    cards.append(card);
  }
  alternatives.hidden=data.options.length===0;
  const manualBasket=data.comparison_mode==='custom_manual_basket';
  for(const row of data.separate_orders.items){
    const seen=row.verified_merchants;
    const label=row.brand+' '+row.product_id+' × '+row.quantity;
    items.append(node('li',manualBasket?label:label+' · '+
      (seen===1?'1 granskad butikskassa för separatköp':
       seen?seen+' granskade butikskassor för separatköp':'aktuellt separatpris saknas')));
  }
  list.hidden=false;
  missing.hidden=!manualBasket&&data.separate_orders.missing_articles.length===0;
  if(manualBasket){
    missing.textContent='Egen inköpslista: bara granskade hela kassor jämförs. Separata beställningar beräknas inte.';
  }else if(!missing.hidden){
    const subtotal=data.separate_orders.verified_subtotal;
    missing.textContent='Separatpris saknas för '+data.separate_orders.missing_articles.join(', ')+'.'+
      (subtotal?' Känd delsumma för övriga artiklar: '+toMoney(subtotal.total)+'.':'');
  }
  const candidates=data.search_links||[];
  search.hidden=candidates.length===0;
  for(const entry of candidates){
    const row=document.createElement('li');
    const link=node('a',entry.merchant+' · '+entry.brand+' '+entry.article);
    link.href=entry.url;
    link.target='_blank';
    link.rel='noopener noreferrer';
    row.append(link);
    links.append(row);
  }
  const result=data.catalog;
  catalog.hidden=!result;
  if(result){
    const labels={
      no_match:'ingen säker katalogträff i sökningen',
      provider_error:'söktjänsten svarade inte som väntat',
      rate_limited:'sökgränsen nåddes',
      provider_unavailable:'söktjänsten nekade åtkomst',
      budget_reached:'den här körningens sökgräns nåddes',
      not_configured:'TinySearch-nyckel saknas'
    };
    const states={
      not_run:'Ingen automatisk sökning gjord. Välj Sök katalogen med TinySearch i startmenyn.',
      invalid:'Den sparade sökningen kunde inte läsas.',
      stale:'Det sparade sökresultatet är för gammalt. Gör en ny sökning.',
      scope_changed:'Sökningen hör till en annan inköpslista.'
    };
    catalogState.textContent=result.state==='catalog_only'?
      'Möjliga träffar från TinySearch. Pris, lager, förpackning och kassa är inte verifierade. '+
        new Date(result.observed).toLocaleString('sv-SE'):states[result.state]||'';
    for(const entry of result.rows){
      const label=entry.merchant+' · '+entry.brand+' '+entry.article;
      if(entry.hits.length===0)catalogRows.append(node('li',label+' · '+labels[entry.status]));
      for(const hit of entry.hits){
        const row=document.createElement('li');
        const link=node('a',label+(hit.kind==='page_mention'?' · omnämns på sidan':' · möjlig produktsida'));
        link.href=hit.url;link.target='_blank';link.rel='noopener noreferrer';
        row.append(link);catalogRows.append(row);
      }
    }
  }
  const report=data.capture_coverage;
  rejected.hidden=!report;
  if(!rejected.hidden){
    coverage.textContent=report.complete?(report.merchants.length===1?
      'En butik har granskats för det här fraktsättet. Ingen prisjämförelse mellan butiker.':
      'Alla butiker i underlaget har granskade priser för samma fraktsätt.'):
      report.merchants.length===1?'Ingen aktuell granskad kassa för det här fraktsättet.':
      'Ofullständig jämförelse. Alternativen ovan gäller bara de priser som gick att granska.';
    const labels={
      verified:'verifierad samfrakt', stale_or_future:'ingen aktuell observation',
      capture_missing:'sparad kassa saknas', checkout_unavailable:'kassan gick inte att läsa',
      checkout_not_purchasable:'senaste kassan är inte bekräftad som köpbar',
      invalid_manual_capture:'ogiltigt eller obekräftat underlag; granska och spara kassan på nytt',
      conflicting_manual_captures:'motstridiga underlag för samma tid',
      too_many_saved_reviews:'för många sparade kassor i sessionen',
      access_blocked:'automatisk åtkomst blockerades', empty_cart:'den hämtade kassan var tom',
      checkout_unconfirmed:'kassan kunde inte verifieras från en läsning av sidan',
      shipping_unconfirmed:'frakten kunde inte verifieras', capture_timeout:'avläsningen tog för lång tid',
      delivery_scope_mismatch:'annat postnummer eller fraktsätt', basket_mismatch:'annan varukorg',
      timestamp_unconfirmed:'observationstid saknas'
    };
    for(const entry of report.merchants)
      stores.append(node('li',entry.merchant+' · '+(labels[entry.status]||'samfrakt inte verifierad')));
  }
}
async function load(){
  if(loading)return;
  loading=true;
  clearTimeout(freshnessTimer);
  const started=performance.now(), wallStarted=Date.now();
  reload.disabled=true;
  status.textContent='Läser kassaunderlagen…';scope.textContent='';
  saving.hidden=alternatives.hidden=list.hidden=rejected.hidden=freshness.hidden=search.hidden=catalog.hidden=true;
  cards.replaceChildren();items.replaceChildren();stores.replaceChildren();links.replaceChildren();catalogRows.replaceChildren();
  try{
    const response=await fetch('/api/purchase-plan',{cache:'no-store'});
    if(!response.ok)throw Error();
    const data=await response.json();
    if(data.next_recheck_at){
      if(!Number.isFinite(data.recheck_after_ms)||data.recheck_after_ms<0)throw Error();
      const elapsed=Math.max(performance.now()-started,Date.now()-wallStarted,0);
      const remaining=data.recheck_after_ms-elapsed;
      freshnessTimer=setTimeout(load,Math.max(50,remaining));
      // Do not paint a winner if its checked snapshot expired in transit.
      if(remaining<=0)return;
    }
    display(data);
  }catch{status.textContent='Kunde inte läsa kassaunderlaget. Kontrollera filerna och läs om.';}
  finally{loading=false;reload.disabled=false;}
}
reload.addEventListener('click',load);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
window.addEventListener('pageshow',event=>{if(event.persisted)load()});
load();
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


def application(evidence, *, reviewed_capture=None, manual_captures=(), basket_file=None, clock=None,
                read_session_reviews=None, read_session_catalog=None, legacy_postcode="12345"):
    """Serve only fixed local files; the browser cannot pass filesystem paths."""
    paths = tuple(evidence)
    manual_files = tuple(manual_captures)
    if basket_file is not None and (paths or reviewed_capture is not None):
        raise ValueError("A custom basket cannot use demo or separate-order evidence")
    if read_session_reviews is not None and (basket_file is None or manual_files):
        raise ValueError("Session reviews require a custom basket without separate manual files")
    if read_session_catalog is not None and basket_file is None:
        raise ValueError("Catalog results require a custom basket")
    if len(manual_files) > 2:
        raise ValueError("Expected at most two manually reviewed files")

    quote_test = quote_test_application()

    def app(env, start_response):
        path = env.get("PATH_INFO")
        if path in ("/offertprov", "/api/offertprov"):
            return quote_test(env, start_response)
        if env.get("REQUEST_METHOD") != "GET":
            status, body = "405 Method Not Allowed", {"error": "method_not_allowed"}
        elif path == "/":
            status, body = "200 OK", HTML
        elif path == "/api/purchase-plan" and env.get("QUERY_STRING"):
            status, body = "400 Bad Request", {"error": "query_not_supported"}
        elif path == "/api/purchase-plan":
            try:
                carts, failures = ([], {}) if reviewed_capture is None else read_capture(
                    _load_json(reviewed_capture), allow_partial=True, expected_postcode=legacy_postcode)
                basket = normalize_basket(_load_json(basket_file)) if basket_file is not None else None
                if read_session_reviews is None:
                    manual = [read_manual(_load_json(p), basket=basket,
                                          legacy_postcode=legacy_postcode, require_available=True)
                              for p in manual_files]
                else:
                    manual, failures = read_session_reviews(basket)
                if len({c.source_url for c in manual}) != len(manual):
                    raise ValueError("Duplicate manually reviewed merchants")
                if any(c.source_url in {other.source_url for other in carts} for c in manual):
                    raise ValueError("Do not combine manual and browser evidence for the same merchant")
                for quote in manual:
                    failures.pop(urlsplit(quote.source_url).hostname.removeprefix("www."), None)
                carts.extend(manual)
                now = None if clock is None else clock()
                documents = basket_cases(basket) if basket is not None else [_load_json(p) for p in paths]
                body = compare_checkout_options(documents, carts, now=now)
                if basket is not None:
                    body["comparison_mode"] = "custom_manual_basket"
                    body["search_links"] = search_links(basket)
                    if read_session_catalog is not None:
                        body["catalog"] = read_session_catalog(basket, now)
                if reviewed_capture is not None or manual_files or basket is not None:
                    body["capture_coverage"] = capture_report(
                        body, failures, expected_merchants=shops_for(basket) if basket is not None else None)
                    if manual_files or basket is not None:
                        body["capture_coverage"]["source"] = "saved_capture_with_manual_review"
                deadline = body["next_recheck_at"]
                # Existing freshness rule includes the exact 24-hour boundary.
                # Round down for the browser so it never paints an already expired response.
                if deadline is None:
                    body["recheck_after_ms"] = None
                else:
                    distance = datetime.fromisoformat(deadline) - datetime.fromisoformat(body["checked_at"])
                    body["recheck_after_ms"] = max(0, ceil(distance.total_seconds() * 1000) - 1)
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
