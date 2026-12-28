// node --test scripts/tests/titans.test.cjs
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { test } = require('node:test');
const root = path.resolve(__dirname, '../..');
const html = fs.readFileSync(path.join(root, 'titans/berkshire/index.html'), 'utf8');
const shared = fs.readFileSync(path.join(root, 'titans/shared/investor.js'), 'utf8');
const sharedCore = shared.slice(0, shared.indexOf('/* 곁들이 표 둘'));
let code = [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)]
  .map(m => m[1]).join('\n')+'\n'+shared;
code = code.slice(0, code.indexOf('/* 곁들이 표 둘'));

function page(data,titan=null) {
  const ctx = {window:titan?{TITAN:titan}:{}, console, data, document:{}, navigator:{languages:['ko-KR']},
    localStorage:{getItem:()=>null}, location:{search:''}, URLSearchParams};
  vm.createContext(ctx);
  vm.runInContext(titan?sharedCore:code, ctx);
  vm.runInContext('RAW=data; LANG="ko"; L10N=D.ko; LOCALE="ko-KR";', ctx);
  return source => vm.runInContext(source, ctx);
}
function book(points) {
  return {quarters:points.map(([period, shares, price])=>({period, holdings:shares?
    [{cusip:'123456789', class:'COM', name:'FIXTURE', shares, value:shares*price}]:[]}))};
}
const stored = JSON.parse(fs.readFileSync(path.join(root, 'data/titans/berkshire.json'), 'utf8'));
// 검산한 분기를 기준으로 고정해, 매주 자동으로 추가되는 새 분기가 검사를 깨지 않게 합니다.
const real = {...stored, quarters:stored.quarters.filter(q=>q.period<='2026-06-30')};

test('options and principal amounts never inflate stock positions or their weights', () => {
  // Pershing Square 2013 Q2: P&G ordinary 8,940,133 + CALL underlying 25,000,000.
  const stock={cusip:'742718109',name:'PROCTER & GAMBLE',class:'COM',shares:8940133,value:688301000};
  const call={...stock,putCall:'CALL',shares:25000000,value:1925000000};
  const note={cusip:'123456789',name:'NOTE',class:'NOTE',type:'PRN',shares:1000000,value:900000};
  const data={quarters:[{period:'2013-06-30',holdings:[stock,call,note]},
    {period:'2013-09-30',holdings:[call,note]},
    {period:'2013-12-31',holdings:[stock,call,note]}]};
  const run=page(data);
  assert.equal(run('merge(RAW.quarters[0]).get("742718").shares'),8940133);
  assert.equal(run('merge(RAW.quarters[1]).size'),0);
  assert.equal(run('build().tc'),688301000);
  assert.equal(run('build().list.length'),1);
  assert.equal(run('build().list[0].w'),100);
  assert.equal(run('build().list[0].isNew'),true);
  assert.equal(run('build().list[0].life.filter(o=>o.exit).length'),1);
});

test('mobile change labels do not invent a quarter comparison in either language', () => {
  const run=page(book([['2026-06-30',10,50]]));
  assert.equal(run('D.ko.mobileChange'),'공시 간 증감');
  assert.equal(run('D.en.mobileChange'),'Share change');
  assert.match(run('D.ko.stockOnly'),/옵션/);
  assert.match(run('D.en.stockOnly'),/options/);
});

test('conflicting share-class split records are unknown only inside the affected interval', () => {
  const run=page(book([['2026-03-31',10,50],['2026-06-30',10,50]]));
  const series=ratio=>({ticker:'FIX',currency:'USD',splitsFrom:'2025-01-01',
    values:[['2026-06-30',50]],splits:{'2026-05-01':ratio}});
  const prices={method:'split-adjusted-close',series:{'123456100':series('2:1'),'123456200':series('3:1')}};
  run('acceptPrices('+JSON.stringify(prices)+');');
  assert.equal(run('realSplit("123456","2026-03-31","2026-06-30")'),undefined);
  assert.equal(run('realSplit("123456","2026-06-30","2026-09-30").sh'),1);
  assert.equal(run('realSplit("123456","2026-01-01","2026-03-31").sh'),1);
});

test('real snapshot: totals and known Apple estimate stay intact', () => {
  const run = page(real);
  assert.equal(run('build().tc'), 299253556246);
  assert.equal(run('build().list.length'), 26);
  assert.ok(Math.abs(run('build().list.find(r=>r.key==="037833").avgCost')-39.59171393884013)<1e-9);
});
test('new and re-entered rows are not labelled held in either language', () => {
  const run = page(real);
  assert.match(run('rowHTML(build().list.find(r=>r.isNew),26,100)'), /class="act">재진입/);
  run('LANG="en";L10N=D.en;');
  assert.match(run('rowHTML(build().list.find(r=>r.isNew),26,100)'), /class="act">Re-entered/);
  const fresh = page(book([['2026-03-31',0,0],['2026-06-30',10,50]]));
  assert.match(fresh('rowHTML(build().list[0],1,100)'), /class="act">신규/);
});
test('periods cover exactly 1, 5, 10 and 15 years with boundary snapshots', () => {
  const run = page(real); run('build();');
  for(const [range,start] of [[4,'2025-06-30'],[20,'2021-06-30'],[40,'2016-06-30'],[60,'2011-06-30']]){
    assert.equal(run(`LRANGE=${range};QS[winStart()]`), start);
  }
});
test('split alone creates neither purchase nor return', () => {
  const run = page(book([['2026-03-31',100,100],['2026-06-30',200,50]]));
  assert.equal(run('build().list[0].dn'),0);
  assert.equal(run('build().list[0].netUSD'),0);
  assert.equal(run('tallyOf(build()).hold'),1);
  assert.equal(run('build().list[0].life.at(-1).dn'),0);
});
test('split with additional buying prices both endpoints in the same units', () => {
  const run = page(book([['2026-03-31',100,100],['2026-06-30',220,50]]));
  assert.equal(run('build().list[0].avgCost'),50);
  assert.equal(run('build().list[0].dn'),20);
});
test('full exit is recorded once without a price and re-entry resets cost', () => {
  const run=page(book([['2025-09-30',100,50],['2025-12-31',0,0],
    ['2026-03-31',0,0],['2026-06-30',20,80]]));
  assert.equal(run('build().list[0].life.filter(o=>o.exit).length'),1);
  assert.equal(run('build().list[0].life.find(o=>o.exit).p'),null);
  assert.equal(run('build().list[0].life.find(o=>o.exit).dn'),-100);
  assert.equal(run('build().list[0].avgCost'),80);
  const svg=run('chartBody(build().list[0],0).svg');
  assert.match(svg,/class="bDn"/);
  assert.equal((svg.match(/M[\d.]+ /g)||[]).length,2);
  assert.doesNotMatch(svg,/NaN|Infinity/);
});
test('prior trade counts include full exits; boundary trades stay outside the window', () => {
  const run=page(real);run('const B=build();LRANGE=60;');
  assert.match(run('chartBody(B.list.find(r=>r.key==="060505"),0).prior'),/매도 <em class="down">2<\/em>건/);
  run('LRANGE=4;');
  run('chartBody(B.list.find(r=>r.key==="037833"),0);');
  assert.equal(run('LIFES[0].pts.find(o=>o.q===QS[winStart()]).mv'),0);
});
test('all real holdings and periods render without invented zero-price exits', () => {
  const run=page(real);run('const B=build();');
  for(const range of [4,20,40,60]) for(let i=0;i<26;i++){
    assert.doesNotMatch(run(`LRANGE=${range};chartBody(B.list[${i}],${i}).svg`),/NaN|Infinity/);
  }
  assert.equal(run('B.list.find(r=>r.key==="674599").life.find(o=>o.exit).q'),'2020-06-30');
  assert.equal(run('B.list.find(r=>r.key==="674599").life.find(o=>o.exit).p'),null);
});

test('buy and sale bars rise from one baseline and cover their whole quarter', () => {
  const run=page(real);run('const B=build();LRANGE=4;LIFEW=320;');
  const svg=run('chartBody(B.list.find(r=>r.key==="037833"),0).svg');
  const bars=[...svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" data-quarter="([^"]+)" data-shares="([\d]+)" class="(bUp|bDn)"/g)];
  assert.equal(bars.length,2);
  for(const bar of bars){
    assert.equal(bar[7],'bDn');
    assert.equal(+bar[3],74); // 300px의 시간축 / 네 분기, 경계의 1px만 띄웁니다.
    assert.ok(+bar[4]>0 && +bar[4]<=27);
  }
  assert.ok(Math.abs((+bars[0][2]+ +bars[0][4])-(+bars[1][2]+ +bars[1][4]))<.02);
  assert.equal(bars[0][5],'2025-09-30');
  assert.equal(bars[0][6],'41787236');
  assert.doesNotMatch(run('chartHTML(B.list[0])'),/lifesum|분기별 주식수 변화/);
});

test('an independent price series covers unheld periods without changing cost or trades', () => {
  const run=page(book([['2025-03-31',0,0],['2025-06-30',10,100],
    ['2025-09-30',0,0],['2025-12-31',10,150]]));
  run('const B=build();const before=B.list[0].avgCost;');
  run(`acceptPrices({method:'split-adjusted-close',series:{'123456':{ticker:'SAMPLE',currency:'USD',values:[
    ['2025-03-31',50],['2025-06-30',105],['2025-09-30',115],['2025-10-01',120],['2025-12-31',160]
  ]}}});chartBody(B.list[0],0);`);
  assert.equal(run('LIFES[0].pricePts.length'),5);
  assert.equal(run('LIFES[0].pricePts[0].q'),'2025-03-31');
  assert.equal(run('LIFES[0].pricePts.find(o=>o.q==="2025-10-01").p'),120);
  assert.equal(run('LIFES[0].pts.find(o=>o.q==="2025-09-30").mv'),-10);
  assert.equal(run('LIFES[0].daily'),true);
  assert.equal(run('build().list[0].avgCost'),run('before'));
});

test('price ingestion rejects invalid dates, zero prices and other currencies', () => {
  const run=page(real);
  run(`acceptPrices({method:'split-adjusted-close',series:{'SAMPLE':{ticker:'X',currency:'USD',values:[
    ['2026-02-31',100],['2026-06-29',0],['2026-06-30',-2],['2026-06-30',10],['2026-06-30',11]
  ]},'EUR':{ticker:'E',currency:'EUR',values:[['2026-06-30',99]]}}});`);
  assert.equal(run('PRICE_SERIES.SAMPLE.values.length'),1);
  assert.equal(run('PRICE_SERIES.SAMPLE.values[0][1]'),11);
  assert.equal(run('PRICE_SERIES.EUR'),undefined);
});

test('stored daily prices cover all current share classes and extend before investor entry', () => {
  // 방문자가 실제로 받는 투자자 몫으로 잽니다 — 공유 창고가 아니라.
  const prices=JSON.parse(fs.readFileSync(path.join(root,'data/titans/prices/berkshire.json'),'utf8'));
  const run=page(real);run('const B=build();const before=B.list.find(r=>r.key==="037833").avgCost;');
  run('acceptPrices('+JSON.stringify(prices)+');');
  assert.equal(run('B.list.filter(r=>!PRICE_SERIES[r.cusip]).length'),0);
  run('LRANGE=60;chartBody(B.list.find(r=>r.key==="037833"),0);');
  assert.ok(run('LIFES[0].pricePts[0].q')<run('B.list.find(r=>r.key==="037833").life[0].q'));
  assert.ok(run('LIFES[0].pricePts.at(-1).q')>'2026-06-30');
  assert.equal(run('build().list.find(r=>r.key==="037833").avgCost'),run('before'));
  run('chartBody(B.list.find(r=>r.key==="02079K"),1);');
  assert.equal(run('LIFES[1].ticker'),prices.series[run('B.list.find(r=>r.key==="02079K").cusip')].ticker);
  assert.notEqual(prices.series['02079K107'].ticker,prices.series['02079K305'].ticker);
  assert.notEqual(prices.series['526057104'].ticker,prices.series['526057302'].ticker);
});

test('daily chart periods follow the latest market date and trades keep calendar-quarter widths', () => {
  const run=page(real);run("acceptPrices({method:'split-adjusted-close',series:{'037833100':{ticker:'AAPL',currency:'USD',values:[['2025-09-17',200],['2026-09-17',300]]}}});const B=build();LIFEW=320;LRANGE=4;");
  assert.equal(run('chartWindow().start'),'2025-09-17');
  assert.equal(run('chartWindow().end'),'2026-09-17');
  const svg=run('chartBody(B.list.find(r=>r.key==="037833"),0).svg');
  const bar=[...svg.matchAll(/<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)" data-quarter="([^"]+)"/g)];
  const partial=bar.find(m=>m[5]==='2025-09-30');
  const complete=bar.find(m=>m[5]==='2025-12-31');
  assert.ok(Math.abs(+partial[3]-(300*13/365-1))<.02);
  assert.ok(Math.abs(+complete[3]-(300*92/365-1))<.02);
  assert.doesNotMatch(svg,/data-quarter="2026-09-30"/);
  assert.match(svg,/2025\.09\.17/);assert.match(svg,/2026\.09\.17/);
  run("PRICE_ASOF='2024-02-29';LRANGE=4;");
  assert.equal(run('chartWindow().start'),'2023-02-28');
});

test('largest sale includes full exits valued at the previous snapshot', () => {
  const run=page(real);
  const state={list:[{name:'TRIM',netUSD:-500}],out:[{name:'FULL EXIT',netUSD:-1000}]};
  // 가격·수량의 곱은 실제 매도 대금이 아닙니다. 기준과 비교 결과를 두 언어에서 확인합니다.
  run(`const saleState=${JSON.stringify(state)};`);
  assert.match(run('says(saleState,{}).join("")'), /Full Exit/);
  assert.doesNotMatch(run('says(saleState,{}).join("")'), /Trim/);
  assert.match(run('tx("tradeBasis")'), /직전/);
  run('LANG="en";L10N=D.en;');
  assert.match(run('says(saleState,{}).join("")'), /Full Exit/);
  assert.match(run('tx("tradeBasis")'), /previous quarter-end/);
  const exit=page(book([['2026-03-31',10,100],['2026-06-30',0,0]]));
  assert.equal(exit('build().out[0].netUSD'), -1000);
  assert.match(exit('says(build(),{}).join("")'), /Fixture/);
});

test('positive tiny weights are not shown as zero and ordinary weights stay rounded', () => {
  const run=page(real);
  assert.equal(run('weightPct(0.00001)'), '<0.1%');
  assert.equal(run('weightPct(0.0999)'), '<0.1%');
  assert.equal(run('weightPct(0.1)'), '0.1%');
  assert.equal(run('weightPct(22.03)'), '22.0%');
  assert.equal(run('weightPct(0)'), '0.0%');
  assert.match(run('rowHTML(build().list.at(-1),26,100)'), /class="wt">&lt;0.1%/);
});

test('a new quarter updates holdings, exits, share changes and chart endpoint', () => {
  const holding=(cusip,shares,price,name)=>({cusip,shares,value:shares*price,name,class:'COM'});
  const data={quarters:[
    {period:'2026-03-31',holdings:[holding('123456789',100,10,'OLD'),holding('234567890',20,10,'KEPT')]},
    {period:'2026-06-30',holdings:[holding('123456789',60,10,'OLD'),holding('234567890',20,10,'KEPT')]}
  ]};
  const before=page(data);
  assert.equal(before('build().cur.period'),'2026-06-30');
  data.quarters.push({period:'2026-09-30',filed:'2026-11-12',holdings:[
    holding('234567890',40,12,'KEPT'),holding('345678901',10,20,'NEW')
  ]});
  const after=page(data);after('const B=build();');
  assert.equal(after('B.cur.period'),'2026-09-30');
  assert.equal(after('B.cur.filed'),'2026-11-12');
  assert.equal(after('B.tc'),680);
  assert.equal(after('B.list.length'),2);
  assert.equal(after('B.out[0].name'),'OLD');
  assert.equal(after('B.list.find(r=>r.name==="KEPT").dn'),20);
  assert.equal(after('B.list.find(r=>r.name==="NEW").isNew'),true);
  assert.equal(after('B.list.find(r=>r.name==="KEPT").life.at(-1).q'),'2026-09-30');
  assert.deepEqual(JSON.parse(after('JSON.stringify(tallyOf(B))')), {nw:1,add:1,trim:0,hold:0,out:1});
});

test('shared text and canonical follow investor settings and the explicit language', () => {
  const run=page(real);
  run('TT.slug="sample";TT.name={en:"Example Capital",ko:"샘플 투자사"};TT.since=2020;');
  assert.match(run('taglineHTML()'),/샘플 투자사/);
  assert.doesNotMatch(run('taglineHTML()'),/버크셔/);
  run('const tags={};document.head={querySelector:sel=>({setAttribute:(attr,val)=>tags[sel+attr]=val})};');
  for(const lang of ['ko','en']){
    run(`LANG="${lang}";L10N=D[LANG];location.search="?lang=${lang}";paintHead();`);
    assert.equal(run('tags[\'link[rel="canonical"]href\']'),`https://itpaidoff.com/titans/sample/?lang=${lang}`);
  }
  assert.match(run('taglineHTML()'),/Example Capital/);
});

test('all investor visuals and calculations come from the shared assets', () => {
  assert.match(html,/href="\.\.\/shared\/investor\.css(\?v=[\w-]+)?"/);
  assert.match(html,/src="\.\.\/shared\/investor\.js(\?v=[\w-]+)?"/);
  assert.doesNotMatch(html,/<style>|function build\(|function chartBody\(/);
  assert.match(shared,/function build\(/);
  assert.match(shared,/function chartBody\(/);
  assert.doesNotMatch(shared,/Berkshire Hathaway|버크셔 해서웨이|berkshire\.json/);
  const run=page(real,{slug:'sample',cik:'123',data:'sample.json',
    name:{en:'Example Capital',ko:'샘플 투자사'},since:2020,prices:'prices.json'});
  assert.equal(run('TT.slug'),'sample');
  assert.match(run('tx("tagline",tName())'),/샘플 투자사/);
  assert.equal(run('build().list.length'),26);
});

test('the static headline is byte-identical to what JavaScript paints', () => {
  const run=page(real);run('LANG="en";L10N=D.en;');
  // 크롤러가 받는 글자와 방문자가 보는 글자가 갈라지면 안 된다. 이름표·이름
  // 강조까지 같은 마크업이어야 하므로 통째로 비교한다.
  assert.equal(html.match(/<h1 id="tagline">([\s\S]*?)<\/h1>/)[1],run('taglineHTML()'));
});

test('the headline mark falls back to initials and never leaves the repository', () => {
  const run=page(real,{slug:'sample',cik:'123',data:'sample.json',
    name:{en:'Example Capital',ko:'샘플 투자사'},since:2020,prices:'prices.json'});
  // 설정이 비어 있으면 **영어 이름의 머리글자**다. 언어를 바꿔도 같아야 한다 —
  // 같은 투자자의 같은 표식이고, monogram() 은 A-Z 만 본다.
  assert.match(run('titanMark()'),/>EC</);
  run('LANG="ko";L10N=D.ko;');
  assert.match(run('titanMark()'),/>EC</);
  assert.doesNotMatch(run('titanMark()'),/https?:/);
  // 경로를 적으면 그림을 쓰되, 못 받으면 같은 타일로 떨어진다.
  run('TT.mark="logo.png";');
  assert.match(run('titanMark()'),/<img src="logo\.png"/);
  assert.match(run('titanMark()'),/onerror=/);
});

test('the quarter heading spells out the span it was computed from', () => {
  const run=page(real);
  // **손으로 적지 않습니다.** 끝날은 공시가 적은 그 날짜이고, 첫날만 분기에서
  // 셉니다 — 새 분기가 들어오면 제목이 저절로 따라옵니다.
  run('LANG="ko";L10N=D.ko;');
  assert.equal(run('tx("quarterHead","2026-06-30")'),
    '2026년 2분기 (2026. 04. 01 ~ 2026. 06. 30)');
  assert.equal(run('tx("quarterHead","2019-03-31")'),
    '2019년 1분기 (2019. 01. 01 ~ 2019. 03. 31)');
  run('LANG="en";L10N=D.en;');
  assert.equal(run('tx("quarterHead","2026-06-30")'),'Q2 2026 (Apr 1 – Jun 30, 2026)');
  assert.equal(run('tx("quarterHead","2020-12-31")'),'Q4 2020 (Oct 1 – Dec 31, 2020)');
  // 제목은 늘 실제 마지막 분기에서 나온다.
  assert.equal(run('tx("quarterHead",build().cur.period)'),'Q2 2026 (Apr 1 – Jun 30, 2026)');
});

test('the fold label says what the next click will do', () => {
  const run=page(real);
  run('LANG="ko";L10N=D.ko;');
  assert.equal(run('tx("foldOpen",16)'),'16개 종목 더 보기');
  assert.equal(run('tx("foldClose",16)'),'16개 종목 숨기기');
  run('LANG="en";L10N=D.en;');
  assert.equal(run('tx("foldOpen",16)'),'Show 16 more');
  assert.equal(run('tx("foldClose",16)'),'Hide 16');
});

test('the record lists only quarters that moved, newest first', () => {
  const run=page(real);run('LANG="ko";L10N=D.ko;');
  // 코카콜라는 111분기를 들고 있지만 분할 보정을 하면 주식수가 한 번도 안 바뀐다.
  // 다 적으면 같은 숫자가 110줄 되풀이되므로 **움직인 분기만** 싣는다.
  const ko=run('recordHTML(build().list.find(r=>r.key==="191216"))');
  assert.equal((ko.match(/<tr><td/g)||[]).length,1);
  assert.match(ko,/집계 전부터 보유/);
  // 첫 공시에 이미 있던 종목에 '진입' 이라고 적으면 그 분기에 샀다는 거짓말이 된다.
  assert.doesNotMatch(ko,/>진입</);
  const ap=run('recordHTML(build().list.find(r=>r.key==="037833"))');
  const dates=[...ap.matchAll(/class="rcq">([\d.]+)</g)].map(m=>m[1]);
  assert.equal(dates.length,26);
  assert.deepEqual(dates,[...dates].sort().reverse());   // 최신이 맨 위
  assert.equal(dates.at(-1),'2016.03.31');
  assert.match(ap,/class="rcq">2016\.03\.31<\/td><td class="rcm">진입/);
});

test('a full exit is recorded without inventing a sale price', () => {
  const run=page(real);run('LANG="ko";L10N=D.ko;');
  // 옥시덴탈은 2020 년에 전량 매도하고 2022 년에 다시 샀다. 다음 공시는 수량이
  // 사라졌다는 것만 알려 주므로 가격·금액 칸은 비운다(9-3-1 의 규칙과 같은 자리).
  const h=run('recordHTML(build().list.find(r=>r.key==="674599"))');
  const out=h.match(/<tr><td class="rcq">([\d.]+)<\/td><td class="rcm down">전량매도<\/td>(.*?)<\/tr>/);
  assert.ok(out,'전량매도 줄이 있어야 한다');
  assert.equal(out[1],'2020.06.30');
  assert.equal((out[2].match(/—/g)||[]).length,3);   // 보유·가격·금액 셋 다 비움
  assert.match(h,/class="rcm">재진입/);
  run('LANG="en";L10N=D.en;');
  assert.match(run('recordHTML(build().list.find(r=>r.key==="674599"))'),/class="rcm down">Exited/);
});

test('the record ignores the period buttons and never says "trade"', () => {
  const run=page(real);run('LANG="ko";L10N=D.ko;const R=build().list.find(r=>r.key==="037833");');
  // 차트는 고른 창을 보여 주고 이 표는 전부다. 기간을 바꿔도 줄 수가 같아야 한다.
  const n=()=>(run('recordHTML(R)').match(/<tr><td/g)||[]).length;
  run('LRANGE=4;'); const one=n();
  run('LRANGE=60;'); assert.equal(n(),one);
  // 13F 는 분기말 스냅샷뿐이라 한 줄은 체결이 아니라 그 분기의 순변화다.
  assert.doesNotMatch(run('tx("recShow")+tx("recHide")'),/거래/);
  run('LANG="en";L10N=D.en;');
  assert.doesNotMatch(run('tx("recShow")+tx("recHide")'),/trade/i);
});

test('the toggle says what the next click does, and the caret is a real triangle', () => {
  const run=page(real);run('LANG="ko";L10N=D.ko;');
  const h=run('recordHTML(build().list.find(r=>r.key==="037833"))');
  // 두 이름표가 다 들어 있고 CSS 가 여닫이에 따라 하나만 보여 준다.
  assert.match(h,/class="recbtn">분기별 보유 변화 보기</);
  assert.match(h,/class="recbtn open">분기별 보유 변화 숨기기</);
  // 건수는 단추 밖이다 — 누르기 전에 분량을 알려 주는 값이지 단추 이름이 아니다.
  assert.match(h,/class="reccnt">26개 분기</);
  // 아래 설명 줄은 유의사항과 겹쳐서 지웠다.
  assert.doesNotMatch(h,/recnote/);
  // **CSS 이스케이프가 파이썬 8진수로 먹혀 `B8`·`BE` 가 찍힌 적이 있다.**
  // 캐럿은 진짜 삼각형이어야 하고, 그 자리에 제어문자가 있으면 안 된다.
  const css=fs.readFileSync(path.join(root,'titans/shared/investor.css'),'utf8');
  assert.match(css,/\.recbtn::before\{content:"\\25B8"/);
  assert.match(css,/details\.rec\[open\] \.recbtn::before\{content:"\\25BE"\}/);
  assert.doesNotMatch(css,/[\x00-\x08\x0b\x0c\x0e-\x1f]/);
});

test('event rows can show the same mark and sector as the list', () => {
  const run=page(real);run('LANG="ko";L10N=D.ko;');
  // **전량매도 줄이 걱정거리였다** — 그 종목은 이번 분기 목록에 없다.
  // 마크는 CUSIP 으로, 섹터는 앞 여섯 자리로 찾으므로 둘 다 살아 있어야 한다.
  run('const O=build().out[0];');
  assert.ok(run('O&&O.cusip'),'전량매도 줄에 CUSIP 이 있어야 한다');
  assert.ok(run('O.key'),'전량매도 줄에 섹터 열쇠가 있어야 한다');
  assert.match(run('markHTML(O)'),/class="mk/);
  run('const I=build().list.find(r=>r.isNew);');
  assert.match(run('markHTML(I)'),/class="mk/);
  // 검사에서는 섹터 표를 안 읽으므로(화면만 받는다) 표를 끼워 길이 확인한다.
  // 실제 값은 브라우저에서 쟀다 — 음료 · 주택건설.
  run('SECTORS={[O.key]:{sic:"2084"},[I.key]:{sic:"1531"}};');
  assert.ok(run('sectorOf(O)').length>0,'전량매도 줄도 섹터가 나와야 한다');
  assert.ok(run('sectorOf(I)').length>0);
  run('SECTORS={};');
  assert.equal(run('sectorOf(O)'),'','모르면 비운다 — 틀린 것을 적지 않는다');
  // 마크를 못 찾아도 화면은 돈다 — 목록과 똑같이 글자 타일로 떨어진다.
  run('TICKERS={};');
  assert.match(run('markHTML({cusip:"G1234567",key:"G12345",name:"Example Ltd"})'),/class="mk/);
});

test('the investor blurb is prose in the page, not strings in the shared screen', () => {
  const css=fs.readFileSync(path.join(root,'titans/shared/investor.css'),'utf8');
  // 사전에 넣으면 JS 가 그리게 되고, JS 를 안 돌리는 크롤러가 받는 페이지에서
  // 통째로 사라진다(본 사이트의 `.about` 과 같은 자리 — CLAUDE.md 6-2).
  assert.doesNotMatch(shared,/Warren Buffett|워런 버핏|holding period is forever/);
  assert.doesNotMatch(css,/Warren Buffett|워런 버핏/);
  const bio=html.match(/<section class="panel bio" id="titan-bio">([\s\S]*?)<\/section>/)[1];
  assert.match(bio,/data-lang="en"/); assert.match(bio,/data-lang="ko"/);
  // 두 언어가 같은 조각 수를 가져야 한쪽만 고치는 실수가 드러난다.
  const count=lg=>bio.match(new RegExp(`data-lang="${lg}"`,'g')).length;
  assert.equal(count('en'),count('ko'));
  // 인용은 출처 없이 싣지 않는다.
  const quotes=bio.match(/<blockquote[\s\S]*?<\/blockquote>/g);
  assert.equal(quotes.length,4);
  for(const q of quotes) assert.match(q,/<cite>[^<]+<\/cite>/);
  // 화면에 보이는 쪽은 CSS 가 고른다 — 한쪽 언어만 보여야 한다.
  assert.match(css,/html\[lang="ko"\][^{]*\.bio \[data-lang="en"\]\{display:none\}/);
  assert.match(css,/html:not\(\[lang="ko"\]\)[^{]*\.bio \[data-lang="ko"\]\{display:none\}/);
  // 그림이 없으면 그림 칸만 빠지고 깨진 그림이 안 남는다.
  assert.match(bio,/onerror="this\.closest\('\.bio'\)\.classList\.add\('nofigure'\)/);
  assert.match(css,/\.bio\.nofigure\{grid-template-columns:minmax\(0,1fr\)\}/);
  // 공통 JS 는 이 덩어리를 머리글 아래 제자리로 옮길 뿐이다.
  assert.match(shared,/getElementById\("titan-bio"\)/);
  assert.match(shared,/insertBefore\(bio,q\)/);
});

test('english counts say "1 quarter", not "1 quarters"', () => {
  const run = page(real);
  run('LANG="en";L10N=D.en;');
  assert.equal(run('tx("recCount",1)'), '1 quarter');
  assert.equal(run('tx("recCount",2)'), '2 quarters');
  assert.equal(run('tx("positions",1)'), '1 position');
  assert.equal(run('tx("positions",26)'), '26 positions');
  assert.equal(run('tx("yr",1)'), '1 year');
  assert.equal(run('tx("yr",1.5)'), '1.5 years');
  assert.equal(run('tx("yr",0.5)'), '6 months');
  // 한국어는 수를 세지 않으므로 그대로다.
  run('LANG="ko";L10N=D.ko;');
  assert.equal(run('tx("recCount",1)'), '1개 분기');
});

test('one word never has to mean three things on the same screen', () => {
  const run = page(real);
  run('LANG="en";L10N=D.en;');
  // 열 머리글은 `Shares held`, 전량매도 줄은 `held 1.5 years` 를 쓴다. 그러니
  // "이번 분기에 안 움직였다"를 또 `held` 라고 부르면 한 낱말이 세 가지가 된다.
  assert.equal(run('tx("same")'), 'unchanged');
  assert.equal(run('tx("kHold")'), 'unchanged');
  // 같은 사건을 계기판과 사건 줄이 다른 이름으로 부르지 않는다.
  assert.equal(run('tx("evOut")'), 'Exited');
  assert.equal(run('tx("rcOut")'), 'Exited');
  assert.match(run('tx("kOut")'), /^exited$/i);
  assert.equal(run('tx("evBack")'), run('tx("rcBack")'));
  // 그 칸에 찍히는 것은 분기 마지막 날이지 공시일이 아니다.
  assert.doesNotMatch(run('tx("rcDate")'), /filing/i);
});

test('the chart labels a quarter with the same number the record shows', () => {
  for (const lang of ['ko','en']) {
    const run = page(real);
    run(`LANG="${lang}";L10N=D.${lang};LOCALE=D.${lang}.locale;`);
    // 애플 2024.06.30 은 −389,368,450 주. 차트 막대 이름표와 표의 `변화` 칸이
    // 같은 수를 두 가지로 적으면 한 줄 안에서 화면이 자기 말을 어긴다.
    assert.equal(run('compShares(389368450)'), run('shortShares(389368450)'));
    assert.equal(run('compShares(333856)'), run('shortShares(333856)'));
  }
  const ko = page(real); ko('LANG="ko";L10N=D.ko;LOCALE="ko-KR";');
  assert.equal(ko('compShares(389368450)'), '3.89억주');
  // 한글은 고정폭에서도 두 칸을 쓴다 — 글자 수로 재면 이웃과 겹친다.
  assert.ok(ko('labWidth("3.89억주")') > ko('labWidth("389.4M")'));
});

test('no dictionary entry is left behind after a feature is removed', () => {
  const a = shared.indexOf('const D={'), b = shared.indexOf('\nconst REDUP');
  const dict = shared.slice(a, b), rest = shared.slice(0, a) + shared.slice(b);
  const keys = [...new Set([...dict.matchAll(/^ {2}([a-zA-Z][a-zA-Z0-9]*)\s*:/gm)].map(m => m[1]))];
  const dead = keys.filter(k => !new RegExp('["\'.]' + k + '\\b').test(rest));
  assert.deepEqual(dead, [], '화면이 안 읽는 사전 키: ' + dead.join(', '));
  // 두 언어가 같은 열쇠를 갖는지도 같이 본다 — 한쪽만 지우는 실수가 제일 잦다.
  const run = page(real);
  assert.deepEqual(run('Object.keys(D.en).sort()'), run('Object.keys(D.ko).sort()'));
});

test('a real 3:2 split is not read as 2:1', () => {
  const run = page(real);
  // 허용차가 ±30% 인데 1.5 ÷ 2 = 0.75, 정확히 25% 차이라 진짜 3:2 가 2:1 의
  // 밴드 안으로 들어왔다. 틀린 배수로 '고치면' 33% 오차가 조용히 박힌다.
  assert.equal(run('splitFactor(1.5, 1.5)'), 1.5);
  // 퍼싱 스퀘어 브룩필드 2025Q4 — 41,020,231 → 61,403,089 주, 가격 ÷1.5
  assert.equal(run('splitFactor(61403089/41020231, 1.5)'), 1.5);
  // 2배 미만은 정확히 맞을 때만. 사람의 매매는 1.500000 에 안 떨어진다.
  assert.equal(run('splitFactor(1.552, 1.140)'), null);   // 애플 2016-06 — 55% 더 산 것
  assert.equal(run('splitFactor(1.429, 1.182)'), null);   // 레너드 2026-03
  // 동그란 숫자로 사면 비율이 정확히 1.5 다 — 가격이 거부권을 쥔다.
  assert.equal(run('splitFactor(1.5, 0.867)'), null);     // GM 2012-09, 주가가 오른 분기
  // 5:4·4:3 은 후보에 없다. 1.25 근처에서는 가격 거부권이 힘을 못 쓴다.
  assert.equal(run('splitFactor(1.2413, 1.032)'), null);  // 셰브런 2021-09
  assert.equal(run('splitFactor(1.25, 1.25)'), null);
  // 진짜 큰 분할은 그대로 잡힌다 — 애플 2020-09 는 분기 중 주가가 27% 올랐다.
  assert.equal(run('splitFactor(3.852, 3.150)'), 4);
  assert.equal(run('splitFactor(2, 2)'), 2);
});

test('the known holdings keep the estimates the split fix must not move', () => {
  const run = page(real);
  // 지금 보유 26종목은 이번 변경으로 하나도 안 움직여야 한다.
  assert.ok(Math.abs(run('build().list.find(r=>r.key==="037833").avgCost')-39.59171393884013)<1e-9);
  assert.equal(run('build().list.length'), 26);
  assert.equal(run('build().tc'), 299253556246);
  assert.equal(run('build().gap'), 1);   // 빠진 분기 없음
});

test('a missing quarter is never passed off as "this quarter"', () => {
  const full = page(real);
  const q = real.quarters.map(x=>x.period);
  const bofa = '060505';
  const trueQ2 = full(`build().list.find(r=>r.key==="${bofa}").dn`);
  // 2026Q1 을 빼면 qs[len-2] 가 두 분기 전이 된다.
  const holed = {...real, quarters: real.quarters.filter(x=>x.period!=='2026-03-31')};
  const run = page(holed);
  assert.equal(run('build().gap'), 2, '빠진 분기를 세지 못했다');
  const twoQ = run(`build().list.find(r=>r.key==="${bofa}").dn`);
  assert.notEqual(twoQ, trueQ2, '두 분기치가 한 분기치와 같을 수 없다');
  // 머리글과 안내 문구가 '이번 분기'라고 우기지 않는다.
  run('LANG="ko";L10N=D.ko;');
  assert.notEqual(run('tx("colQtrGap")'), run('tx("colQtr")'));
  assert.match(run('tx("gapNote","2025-12-31",2)'), /2025년 4분기/);
  run('LANG="en";L10N=D.en;');
  assert.match(run('tx("gapNote","2025-12-31",2)'), /Q4 2025[\s\S]*2 quarters/);
  void q;
});

test('one filing on its own does not turn every holding into a new buy', () => {
  const only = {...real, quarters: real.quarters.slice(-1)};
  const run = page(only);
  assert.equal(run('build().gap'), 0);
  assert.equal(run('build().list.filter(r=>r.isNew).length'), 0, '비교할 공시가 없는데 신규로 찍혔다');
  assert.equal(run('build().list.filter(r=>r.noPrev).length'), 26);
  // 가운데 칸은 '쓸 값이 없다'는 뜻의 줄표만 적는다.
  assert.match(run('rowHTML(build().list[0],26,100)'), /class="act">—</);
});

// 진짜 분할 기록은 `data/titans/prices.json` 에 이미 들어 있다. 화면이 그것을
// 읽게 하면 추측할 필요가 없어진다 — 단, 야후의 `splits` 는 분할 목록이 아니다.
const priceBook = JSON.parse(fs.readFileSync(path.join(root,'data/titans/prices.json'),'utf8'));
function withPrices(data, prices=priceBook){
  const run = page(data);
  run('__P=' + JSON.stringify(prices) + ';acceptPrices(__P);');
  return run;
}

test('a spin-off is not a split, however Yahoo files it', () => {
  const run = page(real);
  // 진짜 액면분할 — 기약분수로 줄이면 작은 정수다.
  assert.equal(run('splitRatio("2.0:1.0")'), 2);
  assert.equal(run('splitRatio("4.0:1.0")'), 4);
  assert.equal(run('splitRatio("7.0:1.0")'), 7);
  assert.equal(run('splitRatio("20.0:1.0")'), 20);
  assert.equal(run('splitRatio("3:2")'), 1.5);
  assert.equal(run('splitRatio("5:4")'), 1.25);
  assert.equal(run('splitRatio("4:3")'), 4/3);
  assert.equal(run('splitRatio("1.0:10.0")'), 0.1);       // 역분할
  // 분할이 아닌 것 — 전부 실제 저장된 값이다.
  for (const notSplit of ['1046.0:1000.0',   // 제퍼리스 2023 스핀오프
                          '1017.0:1000.0',   // 레나 2017
                          '102.0:100.0',     // 레나B 2017 → 51:50
                          '10000.0:9983.0',  // 옥시덴탈 2016
                          '310.0:1.0',       // Ally 전환
                          '2002.0:1000.0',   // 구글 C주 배분
                          '1.0:1.0', '', 'x:y', '0:1'])
    assert.equal(run(`splitRatio(${JSON.stringify(notSplit)})`), null, notSplit+' 를 분할로 받았다');
});

// Freeze the old coverage scenario independently of future cache refreshes.
const legacyPriceBook = structuredClone(priceBook);
for(const s of Object.values(legacyPriceBook.series)){
  delete s.splitsFrom;
  s.splits=Object.fromEntries(Object.entries(s.splits||{}).filter(([day])=>day>='2011-09-23'));
  s.values=s.values.filter(([day])=>day>='2011-09-23');
}
test('the real split record replaces the guess where the data reaches', () => {
  const run = withPrices(real, legacyPriceBook);
  // 애플: 2014 년 7:1 과 2020 년 4:1 이 둘 다 실제로 적혀 있다.
  // vm 밖으로 나온 배열은 프로토타입이 달라 deepEqual 이 걸린다 — 값으로 본다.
  const days = run('JSON.stringify([...SPLIT_BOOK["037833"].days.entries()])');
  assert.equal(days, JSON.stringify([['2014-06-09',7],['2020-08-31',4]]));
  // 그 분할이 든 분기만 배수가 나오고, 없는 분기는 1 이다.
  assert.equal(run('realSplit("037833","2020-06-30","2020-09-30").sh'), 4);
  assert.equal(run('realSplit("037833","2020-06-30","2020-09-30").px'), 4);
  assert.equal(run('realSplit("037833","2021-06-30","2021-09-30").sh'), 1);
  // **자료가 못 미치는 옛 분기는 `undefined` 여야 한다** — 1 이라고 답하면
  // 아메리칸익스프레스 2000 년 3:1 이 통째로 사라진다.
  assert.equal(run('realSplit("025816","2000-03-31","2000-06-30")'), undefined);
  assert.equal(run('realSplit("없는키","2020-06-30","2020-09-30")'), undefined);
  // 스핀오프는 받지 않으므로 제퍼리스에는 분할이 하나도 없다.
  assert.equal(run('(SPLIT_BOOK["47233W"]||{days:new Map()}).days.size'), 0);
});

test('a deeper split scan opens the quarters the guess used to own', () => {
  // 수집기가 상장 때부터 훑으면 `splitsFrom` 이 붙고 15년 창 밖의 분할이 실려 온다.
  // 아메리칸익스프레스 2000-05-11 3:1 이 그 자리다.
  const deep = JSON.parse(JSON.stringify(priceBook));
  for (const [key, one] of Object.entries(deep.series)) {
    one.splitsFrom = '1970-01-01';
    if (key.startsWith('025816')) one.splits = {...one.splits, '2000-05-11': '3.0:1.0'};
  }
  const run = page(real);
  run('__P=' + JSON.stringify(deep) + ';acceptPrices(__P);');
  assert.equal(run('realSplit("025816","2000-03-31","2000-06-30").sh'), 3);
  // 분할이 없던 옛 분기는 1 이다 — 덮은 구간 안이므로 추측기로 넘기지 않는다.
  assert.equal(run('realSplit("025816","2001-03-31","2001-06-30").sh'), 1);
  // **표식이 없는 옛 파일은 예전 그대로** 가격 시작일까지만 덮는다.
  assert.equal(withPrices(real, legacyPriceBook)('realSplit("025816","2000-03-31","2000-06-30")'), undefined);
});

test('a spin-off moves the price basis but never the share count', () => {
  const run = withPrices(real);
  // 제퍼리스 2023-01-17 `1046:1000` — 주식수는 433,558 주 그대로였다.
  const jef = JSON.parse(run('JSON.stringify(realSplit("47233W","2022-09-30","2023-03-31"))'));
  assert.equal(jef.sh, 1);
  assert.ok(Math.abs(jef.px-1.046)<1e-12, '가격 보정이 1.046 이 아니다');
  // 애플 액면분할은 둘이 같다 — 주식수도 가격도 4 배.
  assert.equal(run('realSplit("037833","2020-06-30","2020-09-30").sh'), 4);
  assert.equal(run('realSplit("037833","2020-06-30","2020-09-30").px'), 4);
});

test('only the spun-off holding moves in the legacy coverage fixture', () => {
  const guessed = page(real), measured = withPrices(real, legacyPriceBook);
  const pick = k => `JSON.stringify(build().list.map(r=>[r.key,r.${k}]))`;
  // 주식수·증감은 **한 줄도** 안 움직인다 — 인적분할은 주식수를 안 건드린다.
  assert.equal(measured(pick('dn')), guessed(pick('dn')));
  assert.equal(measured(pick('shares')), guessed(pick('shares')));
  // 평균단가가 달라지는 줄은 제퍼리스 하나뿐이고, 비가 정확히 1.046 이다.
  const A = JSON.parse(guessed(pick('avgCost'))), B = JSON.parse(measured(pick('avgCost')));
  const moved = A.filter(([k,v],i)=>Math.abs(v-B[i][1])>1e-9).map(([k])=>k);
  assert.deepEqual(JSON.parse(JSON.stringify(moved)), ['47233W']);
  const [, before] = A.find(([k])=>k==='47233W'), [, after] = B.find(([k])=>k==='47233W');
  assert.ok(Math.abs(before/after-1.046)<1e-9, `제프리스 비가 1.046 이 아니다: ${before/after}`);
  // 애플은 그대로다(분할 ×4 를 양쪽이 똑같이 잡는다).
  assert.ok(Math.abs(measured('build().list.find(r=>r.key==="037833").avgCost')-39.59171393884013)<1e-9);
});

test('a spin-off restates the price column but leaves every share count alone', () => {
  const guessed = page(real), measured = withPrices(real);
  const life = run => JSON.parse(run('JSON.stringify(build().list.find(r=>r.key==="47233W").life)'));
  const A = life(guessed), B = life(measured);
  assert.equal(A.length, B.length);
  // 주식수와 증감은 한 점도 안 움직인다.
  assert.deepEqual(JSON.parse(JSON.stringify(A.map(o=>[o.q,o.sh,o.dn]))),
                   JSON.parse(JSON.stringify(B.map(o=>[o.q,o.sh,o.dn]))));
  // 스핀오프 이전 분기의 가격만 정확히 1.046 배로 내려간다.
  const before = A.filter((o,i)=>o.p!==null&&Math.abs(o.p-B[i].p)>1e-9);
  assert.ok(before.length >= 1, '가격이 움직인 분기가 없다');
  for (const o of before) {
    const b = B[A.indexOf(o)];
    assert.ok(o.q < '2023-01-17', `${o.q} 는 사건 이후인데 가격이 바뀌었다`);
    assert.ok(Math.abs(o.p/b.p-1.046)<1e-9, `${o.q} 비가 1.046 이 아니다: ${o.p/b.p}`);
  }
});

test('an event in the newest quarter never fakes a share change', () => {
  // 애플은 이번 분기에 한 주도 안 건드렸다. 그 사이에 인적분할이 하나 있었다고
  // 쳐도 `이번 분기` 칸은 0 이어야 한다 — 주식수를 안 건드리는 사건이므로.
  const book = JSON.parse(JSON.stringify(priceBook));
  for (const [key, one] of Object.entries(book.series)) {
    one.splitsFrom = '1998-12-31';
    if (key.startsWith('037833')) one.splits = {...one.splits, '2026-05-01': '1046.0:1000.0'};
  }
  const run = page(real);
  run('__P=' + JSON.stringify(book) + ';acceptPrices(__P);');
  assert.equal(run('build().list.find(r=>r.key==="037833").dn'), 0);
  assert.equal(run('build().list.find(r=>r.key==="037833").shares'), 227917808);
});

test('the adjusted 13F price lands exactly on the stored close', () => {
  // 이 변경의 근거다 — 13F 값 ÷ (그 날짜 이후 사건 전부) == 야후 종가.
  const run = withPrices(real);
  let checked = 0;
  for (const q of real.quarters) for (const h of q.holdings) {
    const s = priceBook.series[h.cusip];
    if (!s || !h.shares || !h.value) continue;
    const close = new Map(s.values).get(q.period);
    if (close === undefined) continue;
    let f = 1;
    for (const [day, text] of Object.entries(s.splits || {}))
      if (day > q.period) f *= run(`adjRatio(${JSON.stringify(text)})`) || 1;
    assert.ok(Math.abs(h.value/h.shares/f - close) <= Math.max(0.01, close*0.001),
      `${s.ticker} ${q.period}: ${h.value/h.shares/f} vs ${close}`);
    checked++;
  }
  assert.ok(checked > 400, `대조한 분기가 너무 적다: ${checked}`);
});

test('every registered investor page follows the same static rules', () => {
  const css=fs.readFileSync(path.join(root,'titans/shared/investor.css'),'utf8');
  const reg=JSON.parse(fs.readFileSync(path.join(root,'data/titans/investors.json'),'utf8'));
  const sitemap=fs.readFileSync(path.join(root,'sitemap.xml'),'utf8');
  assert.ok(reg.investors.filter(i=>i.active).length>=2);
  for(const inv of reg.investors.filter(i=>i.active)){
    const src=fs.readFileSync(path.join(root,`titans/${inv.slug}/index.html`),'utf8');
    const titan=vm.runInNewContext("("+src.match(/window\.TITAN = (\{[\s\S]*?\});/)[1]+")");
    const run=page(real,titan);run('LANG="en";L10N=D.en;');
    const base=`https://itpaidoff.com/titans/${inv.slug}/`;
    // 크롤러가 받는 제목·주소가 JS 가 그리는 것과 같아야 한다.
    assert.equal(src.match(/<title>([^<]*)<\/title>/)[1],run('tx("docTitle",tName(),TT.since)'),inv.slug);
    assert.equal(src.match(/<h1 id="tagline">([\s\S]*?)<\/h1>/)[1],run('taglineHTML()'),inv.slug);
    assert.doesNotMatch(src,/<link rel="canonical"/); // Query-specific canonical is created after choosing the language.
    assert.match(src,new RegExp(`<meta property="og:url" content="${base}">`));
    assert.match(sitemap,new RegExp(`<loc>${base}</loc>`));
    // 다른 투자자의 이름이 복사한 껍데기에 남지 않는다. 자동 요약에는 실제
    // 보유 종목(예: 히말라야의 Berkshire Hathaway)이 들어갈 수 있다.
    // 요약 자체는 원본 데이터와 별도 대조한다(titans-overview.test.cjs).
    const shell=src.replace(/<!-- TITAN-OVERVIEW:START -->[\s\S]*?<!-- TITAN-OVERVIEW:END -->/,'');
    for(const other of reg.investors.filter(o=>o.slug!==inv.slug))
      assert.doesNotMatch(shell,new RegExp(`${other.name.en}|/titans/${other.slug}/|${other.slug}\\.json`),inv.slug);
    const bio=src.match(/<section class="panel bio[^"]*" id="titan-bio">([\s\S]*?)<\/section>/)[1];
    const count=lg=>bio.match(new RegExp(`data-lang="${lg}"`,'g')).length;
    assert.equal(count('en'),count('ko'),inv.slug);
    for(const q of bio.match(/<blockquote[\s\S]*?<\/blockquote>/g)||[])
      assert.match(q,/<cite>[^<]+<\/cite>/,inv.slug);
    // 그림이 있으면 못 받을 때 칸이 빠지고, 없으면 처음부터 칸이 없다.
    // 모든 투자자에 목록과 같은 가상 캐리커처 — 파일이 있고,
    // 못 받으면 칸이 빠진다(2026-09-30).
    assert.match(bio,/<img class="bio-face" src="\.\/face\.webp"/,inv.slug);
    assert.ok(fs.existsSync(path.join(root,'titans',inv.slug,'face.webp')),inv.slug);
    // 그림 밑 '가상 캐리커처' 한 줄은 사용자 결정으로 뺐다(2026-09-30). 가상 그림이라는 말은 alt 에 남긴다.
    assert.doesNotMatch(bio,/<figcaption/,inv.slug);
    assert.match(bio,/alt="Imagined caricature of [^"]+"[^>]*data-alt-ko="[^"]+의 가상 캐리커처"/,inv.slug);
    assert.match(bio,/onerror="this\.closest\('\.bio'\)\.classList\.add\('nofigure'\)/,inv.slug);
  }
  assert.match(css,/\.bio\.nofigure\{grid-template-columns:minmax\(0,1fr\)\}/);
});

test('the list page has one card per registered investor, and the home card points to it', () => {
  const list=fs.readFileSync(path.join(root,'titans/index.html'),'utf8');
  const hub=fs.readFileSync(path.join(root,'index.html'),'utf8');
  const reg=JSON.parse(fs.readFileSync(path.join(root,'data/titans/investors.json'),'utf8'));
  const active=reg.investors.filter(i=>i.active);
  const cards=[...list.matchAll(/<a class="card" href="\/titans\/([a-z0-9-]+)\/" data-slug="([a-z0-9-]+)">([\s\S]*?)<\/a>/g)];
  // 등록 목록과 카드가 같은 순서로 하나씩 — 투자자를 넣고 카드를 빠뜨리면 여기서 멈춘다.
  assert.deepEqual(cards.map(c=>c[1]),active.map(i=>i.slug));
  const run=page(real);
  for(const [,href,slug,body] of cards){
    assert.equal(href,slug);
    const inv=active.find(i=>i.slug===slug);
    // 이름표는 그 투자자 화면 머리글의 것과 같다 — 로고를 넣었으면 같은 그림을 쓰고,
    // 못 받으면 같은 머리글자 타일로 떨어진다. 로고 파일은 저장소 안에 있어야 한다.
    const mono=run(`monogram(${JSON.stringify(inv.name.en)})`);
    const pageSrc=fs.readFileSync(path.join(root,'titans',slug,'index.html'),'utf8');
    const mark=(pageSrc.match(/\bmark\s*:\s*"([^"]*)"/)||[])[1]||'';
    if(mark){
      assert.ok(fs.existsSync(path.join(root,'titans',slug,mark)),`${slug}/${mark}`);
      assert.ok(body.includes(`<span class="tmark img" aria-hidden="true"><img src="${slug}/${mark}" alt="" onerror="this.closest('.tmark').classList.remove('img');this.replaceWith('${mono}')"></span>`),slug);
    }else{
      assert.match(body,new RegExp(`<span class="tmark" aria-hidden="true">${mono}</span>`));
    }
    assert.match(body,new RegExp(`<span data-lang="ko">${inv.name.ko}</span><span data-lang="en">${inv.name.en}</span>`));
    // 카드마다 그 사람의 초상화 — 파일이 저장소에 있고, 못 받으면 그림 칸만 빠진다(2026-09-30).
    assert.ok(body.includes(`<img class="face" src="${slug}/face.webp" width="200" height="200" alt="" onerror="this.remove()">`),slug);
    assert.ok(fs.existsSync(path.join(root,'titans',slug,'face.webp')),`${slug}/face.webp`);
    const count=lg=>body.match(new RegExp(`data-lang="${lg}"`,'g')).length;
    assert.equal(count('en'),count('ko'),slug);
  }
  // 13F 설명·초상화 설명 두 줄은 13F 자료 안내와 겹치거나 불필요해 뺐다(2026-09-30, 사용자 결정).
  assert.doesNotMatch(list,/data-lang="ko">초상화는|The portraits are|분기 마지막 날 하루의 보유/);
  // 숫자는 봇이 만든 작은 요약에서만 읽는다 — 투자자마다 공시책 전체를 받지 않는다.
  assert.match(list,/fetch\("\.\.\/data\/titans\/summary\.json"/);
  assert.match(hub,/<a class="s-service s-titans" href="\/titans\/" data-go="titans"/);
  // 사용자 승인 대문은 투자자 숫자 대신 단체 그림을 보여 줍니다. 목록의 요약 수집은 그대로.
  assert.doesNotMatch(hub,/data\/titans\/summary\.json/);
  assert.doesNotMatch(hub,/data\/titans\/berkshire\.json/);
  // 투자자 화면에서 목록으로 돌아가는 길이 있다(언어를 들고 간다 — data-route).
  assert.match(shared,/<a class="back" href="\/titans\/" data-route="\/titans\/" id="backlist">/);
  assert.match(shared,/el\("backlist"\)\.textContent="← "\+tx\("brand"\)/);
});

test('list cards show the biggest holding on phones and never repeat what the page already says', () => {
  // 휴대폰에서는 한 사람이 한 줄입니다(2026-12-28) — 총액·표·소개 대신 1위 종목 한 줄.
  const list=fs.readFileSync(path.join(root,'titans/index.html'),'utf8');
  const sum=JSON.parse(fs.readFileSync(path.join(root,'data/titans/summary.json'),'utf8')).investors;
  const cards=[...list.matchAll(/<a class="card"[\s\S]*?<\/a>/g)].map(m=>m[0]);
  for(const c of cards) assert.equal((c.match(/<p class="topline"><\/p>/g)||[]).length,1);
  const from=list.indexOf('  const esc=t=>'),to=list.indexOf('  function paint(){');
  const src=list.slice(from,list.indexOf('  function paintHead(){'))+list.slice(list.indexOf('  function readHTML(o){'),to);
  for(const LANG of ['ko','en']){
    const ctx=vm.createContext({LANG});vm.runInContext(src+';this.top=topHTML;this.read=readHTML;',ctx);
    for(const o of sum){
      const line=ctx.top(o),name=o.top[0].name.replace(/&/g,'&amp;').replace(/</g,'&lt;');
      assert.equal(line,`<span>${LANG==='ko'?'1위':'Top'}</span><b>${name}</b><span>${o.top[0].w.toFixed(1)}%</span>`,o.slug);
      // 바로 아래 줄이 분기와 공시일을 적으므로 '최근 공시'·'N년부터 M개 분기' 는 되풀이하지 않는다.
      const read=ctx.read(o);
      assert.doesNotMatch(read,/최근 공시|Latest filing|개 분기|quarters? since|undefined|NaN/,o.slug);
      assert.ok(read.includes(name),o.slug);
    }
    assert.equal(ctx.top({top:[]}),'');
  }
});

test('the service goes by one Korean name everywhere', () => {
  // 사용자 결정(2026-09-30): 첫 화면의 '거장들의 선택' 으로 통일. 같은 것을 두 이름으로 부르면 갈라진다.
  const read=p=>fs.readFileSync(path.join(root,p),'utf8');
  const NAME='거장들의 선택';
  assert.match(read('index.html'),new RegExp(`<span data-lang="ko">${NAME}</span>`));
  assert.match(read('titans/index.html'),new RegExp(`<p class="eyebrow"><span data-lang="ko">${NAME}</span>`));
  assert.match(read('titans/13f/index.html'),new RegExp(`<span data-lang="ko">← ${NAME}</span>`));
  assert.equal(page(real)('D.ko.brand'),NAME);
  for(const p of ['index.html','titans/index.html','titans/13f/index.html','titans/shared/investor.js'])
    assert.doesNotMatch(read(p),/대가들/,p);
});

test('the summary spells company names exactly as the investor page does', () => {
  // publish_titans.title() 는 investor.js title() 을 옮긴 것이다. 모든 공시책의 이름으로 대조한다.
  const {execFileSync}=require('node:child_process');
  const names=new Set();
  for(const f of fs.readdirSync(path.join(root,'data/titans')).filter(f=>/^[a-z0-9-]+\.json$/.test(f))){
    const b=JSON.parse(fs.readFileSync(path.join(root,'data/titans',f),'utf8'));
    for(const q of b.quarters||[]) for(const h of q.holdings||[]) names.add(h.name);
  }
  const list=[...names];
  assert.ok(list.length>200);
  const py=process.platform==='win32'?'python':'python3';
  const out=JSON.parse(execFileSync(py,['-c',
    'import json,sys;sys.path.insert(0,"scripts");import publish_titans as p;print(json.dumps([p.title(n) for n in json.load(sys.stdin)]))'],
    {cwd:root,input:JSON.stringify(list),encoding:'utf8'}));
  const run=page(real);
  const js=run(`${JSON.stringify(list)}.map(title)`);
  assert.deepEqual(out,[...js]);
});

test('every screen carries the same disclaimer and a way to the 13F guide', () => {
  // 사용자가 정한 문구(2026-09-29). 네 화면과 안내 페이지가 **글자까지 같아야** 한다 —
  // 두 벌이 되면 갈라진다. 문구를 바꿀 때는 여기부터 고치고 다섯 곳을 따라 고친다.
  const KO="본 사이트에서 제공하는 시장 지표, 13F 공시 자료와 과거 수익률은 미래의 투자 수익을 보장하지 않습니다. 모든 정보는 참고용이며 투자 권유가 아닙니다. 이를 바탕으로 한 투자 결정의 책임은 전적으로 사용자에게 있습니다.";
  const EN="Past performance is not indicative of future results. All market indicators, 13F filing data and historical returns are provided for informational purposes only and are not investment advice. Any investment decision made on the basis of this information is solely the user's responsibility.";
  const read=p=>fs.readFileSync(path.join(root,p),'utf8');
  for(const p of ['index.html','samuel/index.html','olympics/index.html','titans/index.html','titans/13f/index.html'])
    assert.ok(read(p).includes(`<p class="disc"><span data-lang="ko">${KO}</span><span data-lang="en">${EN}</span></p>`),p);
  const timing=read('timing/index.html');
  assert.ok(timing.includes(`disclaimer:"${KO}"`)&&timing.includes(`disclaimer:"${EN}"`),'timing');
  const run=page(real);
  assert.equal(run('D.ko.disclaimer'),KO);
  assert.equal(run('D.en.disclaimer'),EN);
  // 안내 페이지로 가는 길이 네 화면 모두에 있다.
  for(const [p,s] of [['index.html',read('index.html')],['samuel/index.html',read('samuel/index.html')],['olympics/index.html',read('olympics/index.html')],['titans/index.html',read('titans/index.html')],['timing/index.html',timing],['investor.js',shared]])
    assert.match(s,/href="\/titans\/13f\/(?:\?lang=[^"]*)?"/,p);
  // 실제로 그린 투자자 푸터도 현재 언어를 링크에 전달한다(저장 설정이 없어도 유지).
  for(const lang of ['ko','en']){
    const footer=run(`LANG="${lang}";L10N=D[LANG];globalThis.footEl={innerHTML:""};
      document.getElementById=()=>footEl;paintFoot();footEl.innerHTML`);
    const href=footer.match(/class="guide" href="([^"]+)"/)[1];
    assert.equal(new URL(href,'https://itpaidoff.com').searchParams.get('lang'),lang);
  }
  // 투자자 화면 유의사항은 면책 문구와 안내 링크뿐 — 13F 설명·추정·출처는 안내 페이지가 한다
  // (2026-10-02 사용자 결정). 그린 푸터의 문단이 면책 하나뿐인지 본다.
  for(const lang of ['ko','en']){
    const html=run(`LANG="${lang}";L10N=D[LANG];globalThis.footEl={innerHTML:""};
      document.getElementById=()=>footEl;paintFoot();footEl.innerHTML`);
    assert.equal((html.match(/<p/g)||[]).length,2,lang);   // 면책 + 안내 링크
    assert.doesNotMatch(html,/45|CIK|Form 13F-HR|추정|estimate/i,lang);
  }
  // 안내 페이지: 크롤러용 글이 두 언어로 같은 조각 수, 대표 주소·사이트맵 줄.
  const guide=read('titans/13f/index.html');
  const n=lg=>guide.match(new RegExp(`data-lang="${lg}"`,'g')).length;
  assert.equal(n('ko'),n('en'));
  assert.ok(n('en')>=15);
  assert.doesNotMatch(guide,/<link rel="canonical"/);
  assert.match(read('sitemap.xml'),/<loc>https:\/\/itpaidoff\.com\/titans\/13f\/<\/loc>/);
});

test('every investor page asks for the shared files with the same version tag', () => {
  // 공통 CSS 가 캐시에 남으면 새 HTML 과 옛 CSS 가 섞여 그림이 잘리고 글이 겹칩니다(2026-09-30 실제로 일어남).
  // 공통 파일을 고친 날 이 표식을 여덟 곳 모두 같은 값으로 올립니다.
  const reg=JSON.parse(fs.readFileSync(path.join(root,'data/titans/investors.json'),'utf8'));
  const list=Array.isArray(reg)?reg:(reg.investors||[]);
  const tags=new Set();
  for(const inv of list){
    const html=fs.readFileSync(path.join(root,'titans',inv.slug,'index.html'),'utf8');
    const css=html.match(/href="\.\.\/shared\/investor\.css\?v=([\w-]+)"/);
    const js=html.match(/src="\.\.\/shared\/investor\.js\?v=([\w-]+)"/);
    assert.ok(css&&js,`${inv.slug}: shared files need ?v=`);
    assert.equal(css[1],js[1],`${inv.slug}: css and js tags differ`);
    tags.add(css[1]);
  }
  assert.equal(tags.size,1,'all investor pages use one version tag');
});

/* 요약 문단이 공시책의 이상한 줄 하나로 실패해도 보유 목록은 그려야 합니다
   (2026-10-11). 고치기 전에는 render() 가 그 자리에서 멈춰 목록이 통째로 비었습니다. */
function renderPage(data, overview) {
  const els = {};
  const mk = () => new Proxy({}, {
    get(t, k) {
      if (k in t) return t[k];
      if (typeof k === 'symbol') return undefined;
      if (k === 'classList') return {add(){}, remove(){}, toggle(){}, contains(){ return false; }};
      if (k === 'querySelectorAll') return () => [];
      if (k === 'querySelector') return () => null;
      if (k === 'style' || k === 'dataset') return (t[k] = {});
      if (k === 'clientWidth') return 900;
      return undefined;
    },
    set(t, k, v) { t[k] = v; return true; },
  });
  // body 가 없으면 껍데기를 다시 끼우지 않습니다 — 요소는 getElementById 가 만들어 줍니다.
  const document = {getElementById:id=>els[id]||(els[id]=mk()), querySelectorAll:()=>[], querySelector:()=>null,
    documentElement:mk(), head:{querySelector:()=>mk()}, addEventListener(){}, createElement:()=>mk()};
  const ctx = {window:{addEventListener(){}}, addEventListener(){}, console, data, document,
    navigator:{languages:['ko-KR']}, localStorage:{getItem:()=>null, setItem(){}}, location:{search:''},
    URLSearchParams, setTimeout, clearTimeout, requestAnimationFrame:()=>0};
  vm.createContext(ctx);
  vm.runInContext(code, ctx);
  vm.runInContext('RAW=data; LANG="ko"; L10N=D.ko; LOCALE="ko-KR"; LOADED=true;', ctx);
  els['filing-overview'] = mk(); els['filing-overview'].innerHTML = 'STATIC SNAPSHOT';
  ctx.window.TitanOverview = overview;
  vm.runInContext('render()', ctx);
  const rows = id => (String(els[id]?.innerHTML || '').match(/<li class="row">/g) || []).length;
  return {overview:els['filing-overview'].innerHTML, rows:rows('top')+rows('rest')};
}
test('a holding the summary cannot read keeps the dated static summary and still draws every position', () => {
  const overview = require('../../titans/shared/overview.js');
  const good = renderPage(real, overview);
  assert.match(good.overview, /2026년 2분기 보유 요약/);
  const bad = structuredClone(real);
  bad.quarters.at(-1).holdings.at(-1).name = '';      // 이름 없는 줄 하나 — 요약 생성기가 거부합니다
  assert.throws(() => overview.content(bad, {name:{en:'x', ko:'x'}}), /Invalid overview holding/);
  const kept = renderPage(bad, overview);
  assert.equal(kept.overview, 'STATIC SNAPSHOT');
  assert.equal(kept.rows, good.rows);
  assert.ok(good.rows >= 20);
});
