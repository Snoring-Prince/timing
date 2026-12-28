// node --test scripts/tests/nav.test.cjs — no network or extra packages.
// 서비스 메뉴는 모든 화면이 같은 링크를 같은 순서·같은 이름으로 씁니다(2026-12-05 사용성 검수).
// 메뉴는 화면마다 따로 적혀 있어서(정적 HTML 여섯 장 + 투자자 공통 화면) 한 곳만 고치면
// 갈라집니다. 대문의 메뉴를 기준으로 나머지를 대조합니다.
const fs=require('node:fs'),path=require('node:path');
const {test}=require('node:test'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../..');
const read=p=>fs.readFileSync(path.join(root,p),'utf8');

/* 한 언어의 이름. 이름 안에 휴대폰에서 숨기는 말(.full)이 끼어 있으므로 짝이 맞는 </span>
   까지 읽는다. 온전한 이름과, .full 을 뺀 짧은 이름을 같이 돌려준다. */
function label(inner,lang){
  const open=inner.match(new RegExp(`<span data-(?:lang|copy)="${lang}">`));
  if(!open)return {};
  const from=open.index+open[0].length;let depth=1,end=-1;
  for(const t of inner.slice(from).matchAll(/<(\/?)span\b[^>]*>/g)){depth+=t[1]?-1:1;if(!depth){end=from+t.index;break;}}
  const body=inner.slice(from,end),text=s=>s.replace(/<[^>]+>/g,'');
  return {full:text(body),short:text(body.replace(/<span class="full">[^<]*<\/span>/g,''))};
}
/* 메뉴 블록 하나에서 [주소, 한국어, 영어, aria-current] 를 순서대로 꺼낸다.
   다니엘 화면은 글자 표식이 data-copy 다(그 화면의 클릭 처리기가 data-lang 을 잡는다). */
function menu(src,where){
  const blocks=[...src.matchAll(/<nav\b[^>]*class="[^"]*\bservice-nav\b[^"]*"[^>]*>([\s\S]*?)<\/nav>/g)];
  assert.equal(blocks.length,1,`${where}: exactly one service menu`);
  const body=blocks[0][1];
  return [...body.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/g)].map(([,attrs,inner])=>{
    const href=(attrs.match(/\bhref="([^"]+)"/)||[])[1];
    const route=(attrs.match(/\bdata-route="([^"]+)"/)||[])[1];
    const cur=(attrs.match(/\baria-current="([^"]+)"/)||[])[1]||null;
    const ko=label(inner,'ko'),en=label(inner,'en');
    assert.equal(href,route,`${where}: href and data-route agree (${href})`);
    return {href,ko:ko.full,en:en.full,koShort:ko.short,enShort:en.short,cur};
  });
}

const hub=menu(read('index.html'),'index.html');
const PAGES=[
  // [파일, 지금 켜지는 링크, aria-current 값]
  ['timing/index.html','/timing/','page'],
  ['titans/index.html','/titans/','page'],
  ['titans/13f/index.html','/titans/','true'],      // 13F 자료 안내는 거장들의 선택에 속한다
  ['samuel/index.html','/samuel/','page'],
  ['olympics/index.html','/olympics/','page'],
  ['titans/shared/investor.js','/titans/','true'],  // 투자자 여덟 화면이 같이 쓰는 머리글
];

test('the hub menu lists every service once, home first', () => {
  assert.deepEqual(hub.map(l=>l.href),['/','/timing/','/titans/','/samuel/','/olympics/']);
  for(const l of hub){ assert.ok(l.ko,l.href); assert.ok(l.en,l.href); }
  // 온전한 이름은 서비스 이름 그대로이고, 휴대폰의 짧은 이름은 다섯이 한 줄에 서는 길이다.
  assert.deepEqual(hub.map(l=>l.ko),['홈','다니엘의 타이밍','거장들의 선택','사무엘의 결정','투자 올림픽']);
  assert.deepEqual(hub.map(l=>l.en),['Home','Daniel’s timing','Titans’ picks','Samuel’s decision','Investment Olympics']);
  assert.deepEqual(hub.map(l=>l.koShort),['홈','다니엘','거장들','사무엘','올림픽']);
  assert.deepEqual(hub.map(l=>l.enShort),['Home','Daniel','Titans','Samuel','Olympics']);
  assert.deepEqual(hub.filter(l=>l.cur).map(l=>[l.href,l.cur]),[['/','page']]);
  // 대문의 서비스 카드마다 메뉴에도 같은 주소가 있다 — 카드만 더하고 메뉴를 잊으면 멈춘다.
  const cards=[...read('index.html').matchAll(/<a class="s-service[^"]*" href="([^"]+)"/g)].map(m=>m[1]);
  assert.ok(cards.length>=4);
  for(const c of cards) assert.ok(hub.some(l=>l.href===c),`card ${c} is in the menu`);
});

test('every other page carries the same menu in the same order', () => {
  for(const [file,on,kind] of PAGES){
    const got=menu(read(file),file);
    const names=m=>m.map(({cur,...rest})=>rest);
    assert.deepEqual(names(got),names(hub),file);
    assert.deepEqual(got.filter(l=>l.cur).map(l=>[l.href,l.cur]),[[on,kind]],`${file}: one current link`);
  }
});

test('every page draws its menu from the one shared stylesheet', () => {
  const reg=JSON.parse(read('data/titans/investors.json'));
  const files=['index.html','timing/index.html','titans/index.html','titans/13f/index.html','samuel/index.html','olympics/index.html',
    ...(Array.isArray(reg)?reg:reg.investors).map(inv=>`titans/${inv.slug}/index.html`)];
  const stamps=new Set();
  for(const file of files){
    const m=read(file).match(/<link rel="stylesheet" href="\/shared\/service-nav\.css\?v=([\w-]+)">/);
    assert.ok(m,file);stamps.add(m[1]);
  }
  // 캐시 표식이 갈리면 방문자가 새 화면에 옛 메뉴 모양을 붙이게 된다(9-3 의 그림 사고).
  assert.equal(stamps.size,1,[...stamps].join(' / '));
  // 메뉴 글자·버튼의 모양과 짧은 이름 규칙은 공통 파일 한 곳에만 있다. 전에는 대문·사무엘·
  // 올림픽이 제 것을 따로 갖고 있어서 화면마다 높이와 줄 수가 달랐다.
  const css=read('shared/service-nav.css');
  assert.match(css,/@media\(max-width:700px\)\{[\s\S]*?\.service-nav \.full\{display:none\}/);
  assert.match(css,/\.service-nav a\{[^}]*min-height:44px/);
  for(const file of ['index.html','timing/index.html','titans/index.html','titans/13f/index.html','samuel/style.css','olympics/style.css','titans/shared/investor.css'])
    assert.doesNotMatch(read(file),/(?:nav|\.service-nav) a(?:\[[^\]]*\])?(?::[\w-]+)?\{|\.full\{/,`${file}: no menu look of its own`);
  // 투자자 화면은 몸통 전체를 JS 가 그려서, 화면 전체용 언어 숨김 규칙이 없다 — 메뉴가 스스로 가린다.
  assert.match(read('shared/service-nav.css'),/html\[lang="ko"\] \.service-nav \[data-lang="en"\]/);
});

test('menu links keep the chosen language', () => {
  // 저장 설정이 막혀 있어도 이동한 화면이 같은 언어로 열리게, 주소에 ?lang= 을 붙인다.
  const setsLang=/\[data-route\][\s\S]{0,80}dataset\.route\+["']\?lang=["']\+LANG/;
  for(const file of ['index.html','timing/index.html','titans/index.html','samuel/app.js','olympics/app.js','titans/shared/investor.js'])
    assert.match(read(file),setsLang,file);
  // 13F 자료 안내는 주소 객체로 lang 을 붙인다.
  assert.match(read('titans/13f/index.html'),/querySelectorAll\("\.back,\[data-route\]"\)[\s\S]{0,120}searchParams\.set\("lang",LANG\)/);
});

test('the investor title area links back to the list and jumps to the holdings', () => {
  const js=read('titans/shared/investor.js');
  assert.match(js,/<p class="eyebrow"><a href="\/titans\/" data-route="\/titans\/" id="brand">/);
  assert.match(js,/<a class="back" href="\/titans\/" data-route="\/titans\/" id="backlist">/);
  // 보유 목록으로 곧장 — 목록을 그린 뒤에만 보인다(자료를 못 받으면 갈 곳이 없다).
  assert.match(js,/<p class="jumpline" id="jumpline" hidden><a class="jump" href="#book" id="jumpbook">/);
  assert.match(js,/el\("book"\)\.hidden=false;\s*el\("jumpline"\)\.hidden=false;/);
  assert.match(js,/id="book"/);
});

test('the 13F guide answers its questions from a table of contents', () => {
  const html=read('titans/13f/index.html');
  const toc=html.match(/<nav class="toc"[\s\S]*?<\/nav>/);
  assert.ok(toc,'toc exists');
  const targets=[...toc[0].matchAll(/href="#([\w-]+)"/g)].map(m=>m[1]);
  const heads=[...html.matchAll(/<h2 id="([\w-]+)">/g)].map(m=>m[1]);
  assert.deepEqual(targets,heads,'one question per section, in page order');
  assert.ok(heads.includes('cost'));
  // 투자자 화면의 추정 수익률 설명은 그 절로 바로 간다.
  assert.match(read('titans/shared/investor.js'),/href="\/titans\/13f\/\?lang=\$\{LANG\}#cost"/);
  const count=lg=>toc[0].match(new RegExp(`data-lang="${lg}"`,'g')).length;
  assert.equal(count('ko'),count('en'));
});
