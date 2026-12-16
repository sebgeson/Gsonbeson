/* Offline DOM test. Input is the HTML returned by the real WSGI app. */
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const {html, samples} = JSON.parse(fs.readFileSync(0, 'utf8'));
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const flush = () => new Promise(resolve => setImmediate(resolve));

function setup(sequence) {
  function element() {
    return {textContent:'', hidden:true, children:[], classList:{add(){}},
      append(n){this.children.push(n)}, replaceChildren(){this.children=[]},
      addEventListener(type, fn){this[type]=fn}};
  }
  const dom = {};
  const callbacks = {};
  const queue = [...sequence];
  const state = {count:0, now:0, timer:null};
  vm.runInNewContext(script, {
    document:{querySelector:id=>dom[id]??(dom[id]=element()), createElement:element,
      hidden:false, addEventListener:(type,fn)=>callbacks[type]=fn},
    window:{addEventListener:(type,fn)=>callbacks[type]=fn},
    Intl, Date, Number, Math, Error, performance:{now:()=>state.now},
    setTimeout(fn,ms){state.timer={fn,ms};return 1},
    clearTimeout(){state.timer=null},
    async fetch(path) {
      assert.equal(path,'/api/purchase-plan');
      assert.ok(queue.length,'unexpected fetch');
      state.count++;
      const {delay=0, data, ok=true} = queue.shift();
      return {ok, async json(){state.now+=delay;return data}};
    },
  });
  return {dom, callbacks, state};
}

const prices = x => x.dom['#cards'].children.map(card=>card.children[1].textContent);
(async () => {
  const x = setup([{data:samples.fresh},{data:samples.other},{data:samples.none}]);
  await flush();
  assert.match(prices(x).join('|'), /165.*183.*210/);
  assert.ok(x.state.timer.ms > 0);
  x.state.timer.fn();
  assert.deepEqual(prices(x), [], 'old cards clear before response');
  await flush();
  assert.match(prices(x).join('|'), /^183/);
  assert.equal(prices(x).length,1);
  x.callbacks.visibilitychange();
  await flush();
  assert.deepEqual(prices(x),[]);
  assert.equal(x.dom['#alternatives'].hidden,true);
  assert.match(x.dom['#freshness'].textContent,/Inga aktuella/);
  assert.equal(x.state.timer,null);

  assert.match(x.dom['#stores'].children[0].textContent,/mekanika.*ingen aktuell/);
  const partial = setup([{data:samples.partial}]);
  await flush();
  assert.match(prices(partial).join('|'),/165.*210/);
  assert.match(partial.dom['#coverage'].textContent,/Ofullständig jämförelse/);
  assert.match(partial.dom['#stores'].children[1].textContent,/oljemagasinet.*frakten kunde inte verifieras/);
  const y = setup([{data:{...samples.fresh,recheck_after_ms:1},delay:20},
    {ok:false}]);
  await flush();
  assert.deepEqual(prices(y),[], 'a response expired in transit is never painted');
  assert.equal(y.state.timer.ms,50);
  y.state.timer.fn();
  await flush();
  assert.match(y.dom['#status'].textContent,/Kunde inte läsa/);
  assert.equal(y.state.count,2);
  const n = setup([{data:{...samples.none, search_links:[{
    merchant:'mekanika.se', brand:'Exempel', article:'abc',
    url:'https://www.google.com/search?q=example'
  }]}}]);
  await flush();
  const link=n.dom['#search-links'].children[0].children[0];
  assert.equal(link.href,'https://www.google.com/search?q=example');
  assert.equal(link.rel,'noopener noreferrer');
  assert.match(link.textContent,/mekanika.*Exempel abc/);
  assert.equal(n.dom['#search'].hidden,false);
  assert.deepEqual(prices(n),[], 'search links are never ranked');
  const cat = setup([{data:{...samples.none,catalog:{state:'catalog_only',
    observed:'2026-12-14T01:53:00Z',rows:[
      {merchant:'mekanika.se',brand:'Demo',article:'ABC',status:'found',
       hits:[{kind:'page_mention',url:'https://mekanika.se/kategori/demo'}]},
      {merchant:'oljemagasinet.se',brand:'Demo',article:'ABC',status:'rate_limited',hits:[]}
    ]}}}]);
  await flush();
  assert.equal(cat.dom['#catalog'].hidden,false);
  assert.match(cat.dom['#catalog-state'].textContent,/Pris, lager, förpackning och kassa är inte verifierade/);
  assert.match(cat.dom['#catalog-rows'].children[0].children[0].textContent,/omnämns på sidan/);
  assert.match(cat.dom['#catalog-rows'].children[1].textContent,/sökgränsen nåddes/);
  assert.deepEqual(prices(cat), [], 'catalog candidates are never ranked');
  console.log('DOM: expiry, tab return, stale in transit, and failed reload passed');
})().catch(err=>{console.error(err); process.exitCode=1});
