# Claude Code 일지

형식과 규칙은 `README.md`. **맨 위가 최신이다.** Claude 만 이 파일에 쓴다.

---

## 2026-12-28 · Claude · (이 PR)
사용성 검수 둘째 묶음 — 휴대폰 대문 한 줄에 두 장·거장 목록 한 줄에 한 명·모든 화면 글자 크기·다니엘 지금 값과 두 갈래·짧은 이름 메뉴 (사용자 승인: 대문 B안·목록 A안)
- 파일: index.html(CSS 한 벌로 다시 씀·작은 그림) · titans/index.html(`.topline`) · timing/index.html(`paintNow`·크기) · titans/shared/investor.css·js · titans/*/index.html(표식) · titans/13f · samuel/·olympics/(style.css·메뉴) · shared/service-nav.css·language-picker.css · scripts/tests/nav·home·dashboard·titans.test.cjs · CLAUDE.md(0-4·1번·구조·머리 날짜) · docs/design-system.md(3-2 새로) · 이 일지
- 결과(PR #159): 머지됨(12-26). 머지 뒤 첫 주가 갱신(51923855257) 초록 — ROKU·PSNL·IRDM·BTAIQ 는 `알려진 상태` 로만 찍히고 알림 없음.
- 규칙: 글자 크기는 design-system 3-2 의 자에서만 고른다(읽는 글 15·이름표 13·버튼 14/44px·차트 눈금 12) · 메뉴 모양은 shared/service-nav.css 한 곳, 휴대폰에서 숨길 말은 `<span class="full">` · 질문의 `<br>` 앞에 빈칸 · 새 투자자 카드에 `<p class="topline"></p>` · 공통 파일 표식 2026-12-28.
- 굳힘: 시안의 대문 A안(한 줄에 한 장)·목록 B안은 사용자가 고르지 않음.
- 확인: Python 213·Node 185, 새 검사는 21가지 고장에 전부 걸림. 14화면×한영 556번 넘침·잘림·메뉴 두 줄·오류 0, 차트 568상태 글자 겹침 0, 대비 미달 0, 시안과 픽셀 대조.
- 넘김: 머지 뒤 실제 폰에서 대문·목록·다니엘 첫 화면을 한 번 봐 주시면 됨. 오크트리 2025-09-30 Indivior 줄은 공시의 주식 수·금액 칸이 서로 바뀌어 있음(지금 화면에는 안 나옴) — 손 안 댐.

## 2026-12-26 · Claude · PR #159
거래가 멈춘 종목은 주가 '오류' 대신 '안내 (하실 일 없음)' 한 번 — 사용자가 12-25 알림(BTAIQ)을 붙여 줌
- 파일: scripts/fetch_prices.py(`Truncated`·`last_trade`·`stopped_notice`) · .github/workflows/update-prices.yml(안내 단계) · .gitignore(stopped-alert.txt) · scripts/tests/test_prices.py(새 7건)·fixtures/stopped-listings.json(야후 원문) · CLAUDE.md(9-3·9-3-1·구조·머리 날짜) · 이 일지
- 결과(PR #158): 머지됨(12-22). 첫 Update 13F(51146443576)가 오크트리 3분기를 알림 없이 저장 — 우리 몫 167줄·정정 반영·51종목 $3.13B. 새 10종목 종가도 12-23 에 전부 붙음(`처음 봄` 0).
- 규칙: 이력이 잘려 왔고 야후가 적은 마지막 거래일(바 날짜 아님)이 시장의 마지막 거래일보다 앞이면 멈춘 종목 · 한 번 멈추면 그 날짜가 바뀔 때까지 멈춘 것 · 거래 중인 종목의 잘린 이력과 짝 없는 종목은 그대로 빨간불 · 멈춘 종목이 10개·5% 를 넘으면 시세 쪽 고장으로 보고 매번 빨간불.
- 확인: 12-05~12-26 을 실제 응답으로 되돌려 옛 코드 7번 빨간불(실제와 같은 날) → 새 코드 오류 0·안내 2. 옛 코드와 일부러 망가뜨린 17가지 전부 걸림. Python 213·Node 181 통과.
- 넘김: 끝 — 12-28 항목.

## 2026-12-20 · Claude · PR #158
오크트리 3분기부터 브룩필드 13F 에서 오크트리 몫을 골라 이어 받음 — 사용자 결정("브룩필드 따라가기")
- 파일: data/titans/investors.json(oaktree `reported_by`) · scripts/titans/registry.py(`Reporter`) · scripts/titans/sec.py(`forms`) · scripts/fetch_13f.py(파일 번호로 고르기·정정·13F-NT 기록/알림) · scripts/watch_13f.py · scripts/probe_titans.py(`oaktree-via`) · .github/workflows/update-13f.yml · .gitignore · titans/shared/overview.js · titans/oaktree/index.html(소개 한 문장) · titans/*/index.html(표식 2026-12-20-via) · titans/13f/index.html · sitemap.xml · scripts/tests/test_reported_by.py(새 21건)·titans-overview.test.cjs · CLAUDE.md(9-3 오크트리·9-3-1 감시·구조·머리 날짜) · docs/masters-13f.md(10-2) · 이 일지
- 규칙: 대신 낸 공시는 표지의 순번→파일 번호로 우리 줄만 고른다(순번은 공시마다 바뀜) · 표지 총액은 표 전체와 맞춘다 · 우리 줄이 없으면 그 분기를 저장하지 않는다 · 우리가 직접 낸 분기가 이긴다 · 우리 줄 없는 정정은 조용히, 이번에 처음 생긴 분기의 정정은 안 알림 · 13F-NT 는 기록하고, 이어 받을 곳이 없고 가진 마지막 분기보다 뒤일 때만 알린다.
- 굳힘: 오크트리 몫 = OCM(028-05050)+Oaktree Fund Advisors(028-21340). Russell·Hartree 몫은 2분기에도 오크트리 공시 밖이었으므로 계속 뺀다.
- 확인: Probe Titans 50602987434·50603219060 — 2분기→3분기 발행사 42곳·2분기 주식 금액의 86.0% 이어짐. Python 205·Node 181 통과, 일부러 고장 낸 자리(수집 13·요약 2) 각각 실패. 크로미움 오크트리(3분기 흉내)·13F 안내 × 한영 × 6폭 24번 넘침·오류 0.
- 넘김: 끝 — 12-26 항목. Garrett Motion·Indivior 는 3분기에 없어 전량매도로 보임(둘 다 줄여 오던 종목).

## 2026-12-19 · Claude · PR #157
주가 갱신 알림(IRDM·BTAIQ) 조사 · 설명 글 시험의 고정 숫자 제거 · 오크트리 13F-NT 발견
- 파일: scripts/tests/test_about.py · scripts/probe_titans.py(브룩필드 후보 · 표지 순번 · 번호별 줄 수·금액) · CLAUDE.md(6-2·9-3 오크트리·9-3-1·머리 날짜) · 이 일지
- 결과(PR #156): 머지됨(12-05). 12-06 백테스트가 설명 글 4곳을 처음 고쳐 씀. PSNL 은 12-08 `처음 봄` 한 번 뒤 조용함.
- 규칙: 시험에 봇이 매주 고쳐 쓰는 숫자를 박아 두지 않는다(자료·글에서 센다) · 인수·파산으로 사라진 종목은 첫 토요일 한 번 + 마지막 거래 7일 뒤 `처음 봄` 한 번 울리고 조용해진다 — 코드 안 고침.
- 확인: Probe Splits 50469485369(IRDM·BTAIQ) · Probe Titans 50469606290(오크트리)·50470771326(브룩필드, 이 브랜치). Python 184 통과, 앞으로 8주 고쳐 쓰기를 흉내 내도 통과 · 옛 시험은 3건 실패.
- 넘김: 끝 — 12-20 머지. 오크트리는 사용자가 "브룩필드 따라가기"로 정함(12-20 항목). 봇은 12-13·12-20 에도 설명 글을 고쳐 쓰고 대조 통과(12-20: VIX 8,531일·공포탐욕 3,923일).

## 2026-12-05 · Claude · PR #156
Codex 사용성 검수(12-04) 첫 묶음 — 사용자 승인("첫 묶음부터 PR로")
- 파일: shared/service-nav.css(새) · index.html(메뉴 문턱 980) · timing/index.html(메뉴·차트 탭/키보드·통계 실패 다시 시도) · titans/index.html · titans/13f/index.html(머리글·목차) · titans/shared/investor.css·js(머리글·바로가기·44px) · titans/*/index.html(표식 2026-12-05-nav) · samuel/(메뉴·이름표·내 조건 한 문장) · scripts/publish_samuel_example.cjs · olympics/(메뉴 줄바꿈·출발 줄) · scripts/tests/nav.test.cjs(새 6건)·titans.test.cjs · CLAUDE.md(1번·구조·머리 날짜) · docs/design-system.md
- 규칙: 메뉴는 모든 화면 같은 다섯 링크·같은 순서(대문 기준, nav.test.cjs 가 대조) · 다니엘 메뉴 글자는 data-copy · 손가락 탭은 값을 남기고 마우스는 안 남김 · 받기 실패는 '첫 계산 전'과 다르게 알림.
- 확인: Python 184·Node 180 통과, 메뉴 검사는 일곱 가지 고장에 각각 실패. 크로미움 14화면×한영×6폭 168번 넘침·언어 섞임·오류 0, 메뉴 20폭 문제 0, 탭·끌기·세로 쓸기·키보드·통계 503→다시 시도 확인.
- 넘김: 끝 — 둘째 묶음은 12-28 항목.

## 2026-11-29 · Claude · PR #155
다니엘 화면 설명 글(.about)의 숫자를 봇이 매주 고쳐 씀 — 사용자 요청
- 파일: scripts/check_about.py(`--write`·`flatten`) · scripts/tests/test_about.py(새 15건) · .github/workflows/update-backtest.yml · .github/workflows/check.yml · scripts/notify.py(시험 문구) · timing/index.html(3,904→3,908 · 8,512→8,516) · CLAUDE.md(6-2·구조·머리 날짜) · 이 일지
- 규칙: 숫자 글자만 바꾼다 · 하나라도 막히면(논지 깨짐·'오류' 문턱 초과·문장 못 찾음·숫자 사이 태그) 하나도 안 고치고 `설명 글을 사람이 고쳐야 합니다` · 자료 먼저 저장 · 알림 제목은 멈춘 단계를 따른다.
- 확인: Python 184·Node 174 통과, 지킬 장치 9가지를 하나씩 되돌리면 각각 실패. 실제 글에서 두 번째 실행은 바이트 그대로.
- 넘김: 끝 — 12-06 백테스트가 4곳(3,908→3,913 · 8,516→8,521)을 처음 고쳐 쓰고 대조 통과(main 확인). 시험 세 건이 3,908 을 박아 둬서 깨진 것은 12-19 항목.

## 2026-11-23 · Claude · PR #154
PR #153 검수(Codex 7건, docs/worklog/2026-11-23-pr-153-review.md) 후속 — 사용자가 7건 모두 진행으로 정함
- 파일: titans/shared/overview.js·investor.js · scripts/titans/registry.py · titans/*/index.html(재생성·표식) · titans/13f · data/titans/summary.json(재생성) · samuel/model.js·index.html · shared/stats.js · .github/workflows/update-long.yml · timing/index.html · sitemap.xml · 검사 6건 · CLAUDE.md(5·6-2·9-3-1·9-3-2·구조·머리 날짜)
- 규칙: 요약에 비중 최대 변화 문장 안 씀 · 워런트·신주인수권은 주식 아님(정규식 한 벌, 세 곳 대조) · 사무엘 시작월은 그달 첫 거래일에 BIL 이 있는 달만 · 예시 문단 실패는 가격 저장·올림픽을 막지 않고 따로 알림 · 통계는 로딩 전 클릭을 보관.
- 확인: Python 169·Node 174 통과, 고친 자리마다 되돌리면 실패. 크로미움 투자자 8곳×한영×4폭 문제 0, 오크트리 ALVO 97,982주, 올림픽 Umami 9초 지연에서 옛 0건/새 3건.
- 넘김: 끝 — 11-24 주가 갱신에서 워런트 둘이 `unpriced` 에서 빠지고 새 오류 0, 11-29 장기 이력에서 사무엘 예시가 2007-06·198개 시작월로 다시 써짐(main·실행 기록 확인).

## 2026-11-15 · Claude · PR #152
ROKU·TATT 주가 갱신 알림 — 거래가 멈춘 종목은 알려진 상태로, 이미 받아 온 짝은 토요일 재대조를 10% 로
- 파일: scripts/fetch_prices.py(`Halted`·`SETTLED`·알림 문구) · scripts/tests/test_prices.py(+4건) · CLAUDE.md(9-3-1·머리 날짜) · 이 일지
- 결과(PR #151): 머지됨. 11-04 에 STKL 이 '처음 봄' 으로 한 번 울리고 그 뒤 조용함 확인.
- 확인: Probe Splits(43700981942) — ROKU 마지막 거래 11-06 · OpenFIGI 번호 모름(11-14 로그). TATT 티커 정상, ARK 9월 값만 −3.41%. Python 전체 통과.
- 넘김: 끝 — 11-17 평일 갱신에서 ROKU 가 `처음 봄` 으로 한 번 울리고 `unpriced` 에 들어갔으며, TATT 는 `unpriced` 에서 빠짐(11-17 로그·main 확인).

## 2026-11-03 · Claude · PR #151
STKL 주가 갱신 알림 — 야후가 404 대신 보낸 빈 응답을 같은 알려진 상태로
- 파일: scripts/fetch_prices.py(`EmptyChart`·불일치 문구) · scripts/tests/test_prices.py(+2건) · scripts/probe_splits.py(기호·통화·짧은 원문을 찍음) · CLAUDE.md(9-3-1·오크트리 줄·머리 날짜) · 이 일지
- 결과(PR #150): 머지됨. 11-03 평일 갱신에서 ENLV 10-16~23 복구·알림에서 빠짐 확인. 10-26 은 야후가 지금 안 보내 빠짐(CLAUDE.md 9-3-1).
- 확인: Probe Splits 를 이 브랜치에서 두 번(41614072065 · 41614200482) — STKL 은 HTTP 200 빈 껍데기, 원문을 검사에 그대로 씀. Python 163건 통과.
- 넘김: 머지 뒤 첫 주가 갱신에서 STKL 이 `처음 봄` 으로 한 번 더 울리고 그다음부터 `알려진 상태` 로만 찍히는지 확인.

## 2026-10-31 · Claude · PR #150
ENLV 주가 갱신 알림 — 야후가 병합 기록만 올리고 그 앞 가격을 안 고친 자료를 맞춤
- 파일: scripts/fetch_prices.py(`align_splits`·`basis_shift`) · scripts/tests/test_prices.py(+5건) · CLAUDE.md(9-3-1·머리 날짜) · 이 일지
- 결과(PR #149): 머지됨.
- 확인: Probe Splits(run 41246491953)로 병합 기록 2건 확인 · 저장된 373종목 무변화 · 오늘 상태 재현 0.0344→0.5499.
- 넘김: 머지 뒤 첫 평일 주가 갱신(11-03 예정)에서 ENLV 10-16~23 이 고쳐지고 `unpriced` 에서 빠지는지 확인.

## 2026-10-23 · Claude · PR #149
`/notrack/` 을 열면 그 브라우저를 방문 통계에서 뺌 · 세 번째 언어 보류 기록
- 파일: notrack/index.html(새) · 통계 부르는 6화면(index·timing·titans·titans/13f·samuel·olympics)에 한 줄씩 · scripts/tests/stats.test.cjs(새, 7건) · .github/workflows/check.yml(검사 연결) · CLAUDE.md(5번·6번·구조 트리·머리 날짜) · 다음에 할 일.md(5번 새로) · 이 일지
- 결과(PR #148): 머지됨.
- 근거: 사용자 Umami 캡처(10월 1~23일 방문자 44 · 출처 있는 방문 4 · 구글 0 · 한국 19 미국 11) — 본인 방문이 섞여 판단 불가, 언어 추가 근거 없음.
- 규칙: `cloud.umami.is` 가 이 환경에서 막혀 Umami 원본은 못 봄 — 우리 코드가 직접 Umami 를 안 부르게 해서 그쪽 동작에 기대지 않음.
- 넘김: 투자자별 화면 8개는 원래 통계를 안 부름 — 붙일지는 사용자 판단(할 일 6번).

## 2026-10-23 · Claude · PR #148
Codex PR #146·#147(투자 올림픽 화면 개편) 머지 뒤 확인 · 영어 비교 문장 띄어쓰기 수정 · 올림픽 전용 공유 그림
- 파일: olympics/app.js(한 글자 · 공유 그림 한 줄)·index.html(캐시 표식 · og:image)·og.png(새 그림) · scripts/og/olympics.html·bake.cjs(원본·굽는 도구) · scripts/tests/olympics-presentation.test.cjs(+1건)·seo.test.cjs(+1건) · CLAUDE.md(0-4 백업 순서·6-2 공유 카드·9-3-3·구조 트리·머리 날짜) · 다음에 할 일.md(4번 새로) · 이 일지
- 공유 그림: 사용자가 트래픽 개선안 중 1번을 고름. 미리보기 수집기는 `?lang=` 과 무관하게 정적 HTML 을 읽으므로 한영 한 장 · 숫자 없음. CLAUDE.md 6-2 의 "`?lang=ko` 로 공유하라"는 틀린 안내도 바로잡음.
- 규칙: 이 환경에서 jsdelivr 막힘 — Pretendard 는 npm 패키지에서 받아 로컬에 깔고 구움(CLAUDE.md 6-2).
- 결과(PR #145): 머지됨. 10-20 주가 갱신의 새 요약 단계 둘 초록·티커 변화 없어 커밋 없음·`--check` 통과(예약 확인 끝).
- 확인: #146·#147 PR 검사·Pages 배포 초록. 로컬 Chromium 한영 × 5폭에서 다섯 사람 흐름 전부 정상(CLAUDE.md 9-3-3 머지 뒤 확인).
- 규칙: codex.md 의 "(이 PR)" 두 줄(#146·#147)은 Codex 일지라 손대지 않음.
- 확인(덤): ET 10-12·10-13 종가가 10-23 평일 갱신에서 채워짐 — 추적 끝(CLAUDE.md 9-3-1).
- 넘김: 공개 주소의 실제 화면은 사용자 브라우저로만 볼 수 있음.

## 2026-10-19 · Claude · PR #145
다 쓴 브랜치 29개 정리 — 어시스턴트는 못 지워서 사용자가 GitHub 웹에서 지움
- 파일: CLAUDE.md(10번 · 머리 날짜) · 다음에 할 일.md(4번 삭제, 번호 당김) · 이 일지
- 결과(PR #144): 머지됨.
- 확인: 지우기 전 29개 모두 GitHub 비교로 main 대비 앞선 커밋 0 · 연결 PR 전부 머지. 지운 뒤 남은 것 16개(main · backup/ 14 · 이 작업 브랜치), 열린 PR 0.
- 규칙: 어시스턴트는 브랜치 삭제 403(push·API 둘 다) — 목록만 드리고 사용자가 지움. 얕은 저장소라 로컬 rev-list 로 머지 여부를 세지 말 것(CLAUDE.md 10번).
- 넘김: 10-20 주가 갱신 확인은 예약된 그대로.

## 2026-10-18 · Claude · PR #144
Search Console 확인 기록 — 사용자 화면 캡처로 함께 봄
- 파일: CLAUDE.md(6-2 새 항목 · 머리 날짜) · 다음에 할 일.md(1번) · 이 일지
- 결과(PR #143): 머지됨. 10-18 예약 작업(백테스트·장기 이력·올림픽·13F 전체 확인) 모두 초록.
- 확인: 올림픽 등록됨 · 사무엘은 구글이 모르던 주소 → 사용자가 색인 요청 · 사이트맵 10-17 읽음 42개 · 중복 6개(5개 `?lang=en` 정상, 히말라야 `?lang=ko` 하나 지켜봄).
- 규칙: 어시스턴트는 Search Console 에 못 들어감 — 사용자 캡처로만 확인, 같은 주소 색인 요청 반복 안 함(CLAUDE.md 6-2).
- 넘김: 1~2주 뒤 사무엘 등록 여부와 중복 목록의 `?lang=ko` 증가 여부는 사용자가 볼 일(할 일 1번). 10-20 주가 갱신 확인은 예약된 그대로.

## 2026-10-17 · Claude · PR #143
실시간 중계소 새 코드(VIX 선택 응답)를 사용자와 같이 클라우드플레어에 배포 · 확인
- 파일: CLAUDE.md(8-2 · 9-2) · 다음에 할 일.md(1번 삭제) · 이 일지
- 결과(PR #142): 머지됨.
- 확인: 배포 전 운영 응답에 vix 있음 → 편집기 미리 보기에서 vix 없음 → 배포 뒤 운영 `?quotes=spx,ndx,fng` 는 셋만, 인자 없으면 넷.
- 규칙: `workers/live.js` 는 머지해도 운영에 안 들어감 — 사용자 붙여넣기 후 운영 응답으로 확인(CLAUDE.md 9-2).
- 넘김: 없음(10-20 주가 갱신 확인은 그대로 예약).

## 2026-10-17 · Claude · PR #142
사용자 할 일 목록(`다음에 할 일.md`)을 현재 상태로 다시 씀 · Codex 넘김 두 건 실제 실행 확인
- 파일: 다음에 할 일.md · CLAUDE.md(0-4 최신 백업 번호 · 머리 날짜) · 이 일지
- 결과(PR #141): 머지됨. Pages 배포 성공.
- 확인: Codex 10-08 넘김(update-long → olympics 연결) — 10-11 실행에서 두 작업 모두 초록, `투자 올림픽 기록 갱신` 커밋 생김.
  Codex 10-10 넘김(13F 수집 뒤 한영 요약 재생성) — 10-17 실행까지 그 단계 초록, main 에서 `--check` 통과.
- 규칙: 할 일 목록의 브랜치 안내가 `backup/` 두 개만 남기라고 해서 v1.1~v1.12 를 지우게 만들 수 있었음 — 고침.
  빠져 있던 클라우드플레어 중계소 재배포(CLAUDE.md 8-2)를 1번으로 올림.
- 넘김: 10-20 주가 갱신의 요약 단계 확인(예약됨). 이 할 일 목록은 세션 끝에 한 번씩 맞는지 볼 것.

## 2026-10-17 · Claude · PR #141
PR #140 머지 확인 · ET 10-12·10-13 빈칸 기록 정정
- 파일: CLAUDE.md(9-3-1 ET 항목) · 이 일지
- 결과(PR #140): 머지됨. main 에서 `publish_titans_overviews.cjs --check` 통과, Pages 배포 성공.
- 규칙: ET 의 두 날은 야후가 값을 비워 보내는 것으로 보임 — 지어내지 않음(CLAUDE.md 9-3-1).
- 넘김: 머지 뒤 첫 주가 갱신(10-20 화)에서 `투자자 요약 티커 반영` 단계가 초록인지, 티커가 바뀐 날에만 `투자자 요약 티커 갱신` 커밋이 생기는지 확인.

## 2026-10-11 · Claude · PR #140
Codex PR #139(투자자 최신 보유 요약) 검수 후속 — 이상 자료에도 목록 유지, 등록 직후 투자자, 티커 표기
- 파일: titans/shared/overview.js · titans/shared/investor.js · scripts/publish_titans_overviews.cjs · titans/<slug>/index.html ×8(요약 재생성·캐시 표식) · .github/workflows/update-prices.yml · scripts/tests/titans-overview.test.cjs · scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #138): 머지됨. Codex PR #139 도 머지된 상태에서 시작.
- 규칙: CLAUDE.md 6-2 의 2026-10-11 후속. 공통 파일 표식 ?v=2026-10-11-ticker. 티커는 그 페이지의 prices/<slug>.json 만 씀.
- 넘김: 머지 뒤 첫 주가 갱신(화~토 02:23 UTC)에서 `투자자 요약 티커 갱신` 커밋이 필요할 때만 생기는지 확인.
- 10-15 추가: 10-14 주가 갱신 실패(ET 마지막 종가가 7일 넘게 낡음)를 조사 — 야후 쪽 일시 고장, 10-15 정찰에서 정상(3,780바). 코드 변경 없음(CLAUDE.md 9-3-1). ET 의 10-12·10-13 빈칸이 다음 갱신에서 채워졌는지만 보면 됨.

## 2026-10-10 · Claude · PR #138
토요일 종가 알림(ET) 조사 — 야후 일봉이 52개로 잘려 온 것, 검사가 막음. 오류 문구에 숫자 추가
- 파일: scripts/fetch_prices.py · scripts/probe_splits.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #125): 머지됨.
- 규칙: 원인과 정찰 결과는 CLAUDE.md 9-3-1 의 2026-10-10 항목. 판정 기준은 안 바꿈.
- 넘김: 다음 토요일(10-17) 알림에 ET 가 또 나오면 숫자를 보고, 두세 주 계속되면 '알려진 상태'로 돌릴지 사용자와 정함. (10-15: 야후 쪽에서 풀림 — 위 항목)

## 2026-10-02 · Claude · PR #125
투자자 화면 유의사항에서 13F 설명·추정 설명 두 줄과 출처(CIK) 줄 삭제
- 파일: titans/shared/investor.js · titans/<slug>/index.html ×8(캐시 표식) · scripts/tests/titans.test.cjs · CLAUDE.md · 이 일지
- 결과(PR #124): 머지됨.
- 규칙: 유의사항은 면책 문구 + 13F 자료 안내 링크뿐(검사). 공통 파일 표식 ?v=2026-10-02.
- 넘김: 없음.

## 2026-09-30 · Claude · PR #124
투자자 목록 발 두 줄(13F 설명·초상화 설명)과 투자자 화면 '가상 캐리커처' 캡션 삭제
- 파일: titans/index.html · titans/<slug>/index.html ×8 · titans/shared/investor.css · scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #123): 머지됨.
- 규칙: 공통 파일 표식 ?v=2026-09-30-2 로 올림. alt 의 가상 그림 표기는 남김(검사).
- 넘김: 없음.

## 2026-09-30 · Claude · PR #123
첫 화면 카드를 통째 링크로 — 눈썹줄·이야기 여닫이·오른쪽 아래 링크 삭제, 올리면 버튼 색 반전
- 파일: index.html · scripts/tests/home.test.cjs · scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #122): 머지됨.
- 규칙: 바꾸기 전 자리 backup/v1.5. 카드 안에 링크·버튼을 넣지 않음(검사). 이야기 글이 빠져 대문 본문이 줄었음 — CLAUDE.md 1번.
- 넘김: 없음.

## 2026-09-30 · Claude · PR #122
투자자 화면 그림이 잘리고 글과 겹치던 것 — 공통 파일 캐시 표식 + 그림 줄임
- 파일: titans/<slug>/index.html ×8 · titans/shared/investor.css · scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #121): 머지됨 — 그런데 사용자 화면에서 옛 CSS 와 섞여 그림 잘림·겹침(재현함).
- 규칙: 공통 CSS·JS 를 고치면 여덟 페이지의 ?v= 날짜를 같이 올림(검사). 그림은 자르지 않음(contain) 150/120px.
- 넘김: 없음.

## 2026-09-30 · Claude · PR #121
투자자 화면 여덟 곳 소개에 가상 캐리커처 · 버크셔 팝아트 초상 교체
- 파일: titans/<slug>/index.html ×8 · titans/shared/investor.css · titans/berkshire/portrait.webp(삭제) ·
  scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #120): 머지됨 — 목록 새 디자인·초상화·이름 통일.
- 규칙: 바꾸기 전 자리 backup/v1.4. 그림은 목록과 같은 face.webp, 캡션 '가상 캐리커처' 필수.
- 넘김: 없음.

## 2026-09-30 · Claude · PR #120
투자자 목록을 첫 화면 결로 + 카드마다 초상화 + 이름 통일
- 파일: titans/index.html · titans/<slug>/face.webp ×8(새) · scripts/tests/titans.test.cjs · CLAUDE.md · design-system.md · 이 일지
- 결과(PR #118·#119, Codex): 확인함 — 안내 문구 정확성 수정 맞음, 새 첫 화면 넘침·오류 0.
- 규칙: 바꾸기 전 자리 backup/v1.3. 투자자 화면은 계측기 결 그대로.
- 추가: 이름을 '거장들의 선택' 으로 통일(사용자 결정) · 초상화 짝 사용자 확인.
- 넘김: (다음 PR 에서 해결) 투자자 화면 그림.

## 2026-09-29 · Claude · PR #117
면책 문구 한 벌 + 13F 자료 안내 페이지(`/titans/13f/`)
- 파일: index.html · timing/index.html · titans/index.html · titans/13f/index.html(새) ·
  titans/shared/investor.js·.css · sitemap.xml · scripts/tests/titans.test.cjs · CLAUDE.md · 이 일지
- 결과(PR #116): 로고 여덟 곳 사이트에 나옴(사용자 확인).
- 규칙: 면책 문구는 다섯 곳이 글자까지 같음(검사). 투자자 화면 유의사항은 두 줄 + 출처 + 면책 + 안내 링크.
  안내 글은 코드의 계산을 옮긴 것 — 계산을 바꾸면 같이 고친다.
- 넘김: 없음.

## 2026-09-29 · Claude · PR #116
투자사 로고 여덟 곳 — 투자자 화면 머리글과 목록 카드
- 파일: titans/<slug>/logo.webp ×8(새) · titans/<slug>/index.html ×8(mark·정적 h1) · titans/index.html ·
  scripts/tests/titans.test.cjs · docs/design-system.md · CLAUDE.md · 이 일지
- 결과(PR #115): 누뱅크 종가 붙음(NU). 남은 짝 없음 8개는 전부 알려진 상태.
- 규칙: 사용자가 준 그림만 씀(자동 경로 없음 — elbstream CIK 요청 400). 심벌만 자르거나 여백만 자름.
  못 받으면 머리글자 타일.
- 검사: Python 127 · Node 68. 로고 파일 삭제·카드 경로 오류를 넣으면 각각 1건 실패.
  브라우저: 목록·버크셔·ARK·듀케인 × 두 언어 × 320/390/900px, 가로 넘침 0·JS 오류 0·로고 8/8, 그림 막으면 타일.
- 넘김: 없음.

## 2026-09-29 · Claude · PR #115
누뱅크 종가 짝 — OpenFIGI 이름의 `/소재지` 꼬리를 떼고 비교
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #114): ARK 39분기 · 종가 186종류 중 184 · prices/ark.json 압축 2.36MB.
  빨간불 둘 = 누뱅크(`NU HOLDINGS LTD/CAYMAN ISL-A`, 우리 구멍) · Octave(SDR, 정상 거부).
- 규칙: `/소재지` 만 떼고 `-A` 꼬리는 남김. 끝이 `-X` 인 28글자 이름은 잘린 이름으로 안 봄.
- 검사: Python 127(새 1) · Node 68. 두 고침을 하나씩 되돌리면 새 검사가 실패.
- 결정: ARK 종가 파일은 자르지 않고 184종목 전부(사용자 — "이정도는 다 넣자", 압축 2.36MB).
- 넘김: 머지 뒤 다음 종가 실행에서 NU 가 붙는지 확인.

## 2026-09-29 · Claude · PR #114
캐시 우드(ARK 인베스트) 화면 — 여덟 번째 투자자
- 파일: titans/ark/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  sitemap.xml · CLAUDE.md · docs/masters-13f.md · 이 일지. 코드 변경 없음.
- 결과(PR #113 정찰): CIK 맞음 · 13F 39건(2016~) · 184종목 · 상위 50 이 88% · 달러 단위 정상.
- 규칙: 184종목 전부(사용자 — 넣고 나서 자를지 봄) · 13F 만 · 인용 없음 · 이름표 AI.
- 넘김: 머지 뒤 Update 13F → 끝나면 Update Titans Prices. `data/titans/prices/ark.json` 크기를
  재서(gzip) 사용자와 자를지 정함. 짝 없는 종목은 `unpriced` 로 남음.

## 2026-09-29 · Claude · PR #113
캐시 우드(ARK) 정찰 후보 추가 — 새 봇 없이 13F 로 넣기 위한 첫걸음
- 파일: scripts/probe_titans.py · CLAUDE.md · 이 일지
- 결과(PR #112): 머지됨.
- 규칙: ARK 도 다른 일곱 명과 같은 13F 수집기로. 매일 공개 자료는 쓰지 않음(사용자 판단).
- 넘김: 머지 뒤 Probe Titans 를 only=`ark,berkshire` 로. CIK 이름 · 종목 수 · 상위 50 비중 ·
  분기마다 새로 드는 비율 · 옵션/ETF 비중을 보고 사용자와 넣을지 정함.

## 2026-09-29 · Claude · PR #112
Codex 통합 검수(PR #88–#111) 세 건 수정 — 사용자가 보고서를 건넴, 셋 다 코드로 재현 확인
- 파일: scripts/fetch_13f.py · scripts/watch_13f.py · titans/index.html ·
  scripts/tests/test_fetch_13f.py · scripts/tests/test_13f_watch.py · CLAUDE.md · 이 일지
- 결과(PR #111): JBS 종가 붙음(323일) · 듀케인 85/86 · 테바만 알려진 상태.
- R1: 저장된 분기에 짝 접수번호가 새로 생기면 다시 합침 · 짝의 단독 기록 삭제 · 짝 실패면 그대로 둠.
- R2: 감시기가 `original-pre-xml` 도 이미 아는 접수로 봄.
- R3: /titans/ 언어 버튼 `flex:none`·`nowrap` — 320/360px 51/36px → 21px(고치기 전 재현 확인).
- 검사: Python 126(새 4) · Node 68. 고친 곳을 하나씩 되돌리면 새 검사가 각각 실패.
- 넘김: 없음. 자료 파일은 안 바뀜(지금 퍼싱 네 분기는 이미 짝이 붙어 있어 다시 만들지 않음).

## 2026-09-29 · Claude · PR #111
종가 요청이 429(너무 잦음)를 받으면 1분 쉬고 다시 묻기
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #110): STX·TBBB·BTDR 붙음 · 테바는 OpenFIGI 가 번호를 모름(알려진 상태) ·
  JBS 는 이름 검색 세 번째에 HTTP 429.
- 규칙: 429 면 Retry-After(최대 120초), 없으면 60초 쉬고 다시(최대 3번). 다른 오류는 예전 5·10초.
- 넘김: 머지 뒤 Update Titans Prices. JBS 가 붙는지(못 붙으면 `class search rejected · raw` 줄) 볼 것.

## 2026-09-28 · Claude · PR #110
드러켄밀러 종가 짝 찾기 — 잘린 공시 이름 · 종류 글자 뒤 낱말 · N.V.
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #109): 53분기 · 천 달러 14분기 전부 prev-quarter 로 바로잡힘 · 종가 첫 실행 새 짝 없음 5
  (STX·TBBB·BTDR·JBS·TEVA — 표시 티커는 짐작, 로그 확인 전).
- 규칙: 공시 이름 28글자면 끝 낱말 빼고 비교 · `HLDNGS` 버림 · `CL A COM/ORD SHS/SHS` 도 이름 검색 ·
  `N.V.` 붙여서 버림 · 미국 번호 짝이 하나가 아니면 원본 출력. 전부 종가 대조(2%) 그대로.
- 넘김: 머지 뒤 Update Titans Prices. 시게이트·BBB Foods·Bitdeer·JBS 넷이 붙는지(못 붙으면
  `class search rejected · raw` 줄), 테바의 `exact mapping gave … raw` 줄이 무엇인지 볼 것.

## 2026-09-28 · Claude · PR #109
드러켄밀러(듀케인 패밀리 오피스) 화면 — 일곱 번째 투자자
- 파일: titans/duquesne/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  sitemap.xml · CLAUDE.md · docs/masters-13f.md · 이 일지. 코드 변경 없음.
- 결과(PR #108): 퍼싱 53분기 · 겹친 네 분기 합쳐짐(12줄) · 하워드 휴즈 27,852,064주 · 14종목 종가 전부.
- 규칙: 85종목 전부 · "주식 부분만" · 천 달러 단위는 `unit_by` 에 맡김 · 인용 없음.
- 넘김: 머지 뒤 Update 13F → 끝난 뒤 Update Titans Prices. 2022-12-31 이후 분기에 `unit_by:
  prev-quarter` 가 붙어 총액이 끊김 없이 이어지는지(1000배 튀지 않는지) 볼 것. 종가는 해외 종목
  몇 개가 처음 한 번 빨간불일 수 있음 — 로그의 원본 응답을 보고 판단.

## 2026-09-28 · Claude · PR #108
애크먼(퍼싱 스퀘어) 화면 — 여섯 번째 투자자, 겹친 분기 합치기
- 파일: scripts/fetch_13f.py · scripts/titans/registry.py · scripts/tests/test_fetch_13f.py ·
  titans/pershing/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  sitemap.xml · CLAUDE.md · docs/masters-13f.md · 이 일지
- 결과(PR #107): 하워드 휴즈 펀드 18,852,064 + 지주회사 9,000,000 = 합쳐 낸 2분기 27,852,064 (네 분기 모두).
- 규칙: predecessors 의 `merge: true` → 겹친 분기는 두 원본을 `combine()` 으로 더함. 같은 주식 수·금액
  (1% 안)이면 중복으로 한 번만(`merged_dups`). 정정은 낸 법인의 원본에만. 짝을 못 받으면 그 분기 안 씀.
- 넘김: 머지 뒤 Update 13F → 끝난 뒤 Update Titans Prices. 13F 로그에서 2025-06-30~2026-03-31 에
  `⊕ 예전 번호 공시 1건과 합침` 이 붙고 공시 총액 ✓ 인지, 하워드 휴즈가 27,852,064주인지 볼 것.

## 2026-09-28 · Claude · PR #107
애크먼 정찰 6차 — 겹친 분기의 하워드 휴즈
- 파일: scripts/probe_titans.py · CLAUDE.md · 이 일지
- 결과(PR #106): 새 번호 = 퍼싱 지주회사, 2분기는 그룹 전체(6곳 전부 퍼싱 계열) · 1분기와 이어짐.
  단 새 번호가 2025-06-30~2026-03-31 에 하워드 휴즈 한 종목을 따로 냄(두 번호가 같은 분기를 냄).
- 사용자 판단: 겹친 분기는 합치고 중복만 뺀다.
- 규칙: 이어짐 확인은 옛 번호가 멈춘 뒤의 첫 분기와 견줌(−274일 버그). 겹친 분기마다 둘 다
  있는 종목의 주식 수(옛·새·합)와 합쳐 낸 첫 분기(2026-06-30)의 주식 수를 찍음.
- 넘김: `pershing` 으로 Probe Titans. 합 ≈ 2분기면 더하기, 한쪽 ≈ 2분기면 한 번만. 그다음 등록 —
  fetch_13f 에 '겹친 분기 합치기'(predecessor 옵션)를 넣고 화면·카드·사이트맵.

## 2026-09-28 · Claude · PR #106
애크먼 정찰 5차 — 대신 신고자(PERSHING SQUARE INC.)
- 파일: scripts/probe_titans.py · CLAUDE.md · 이 일지
- 결과(PR #105): 에이온 AON · 리버티 C주 LBTYK 로 붙음. 6-30 종가가 공시 값과 소수까지 같음.
- 규칙: pershing 후보에 0002026053 을 더하고 옛 번호를 predecessor 로 — 이어짐 확인이 돈다.
  최신 분기 표지의 보고 종류·함께 실린 운용사·줄마다 다른 운용사 번호를 찍음.
- 넘김: Probe Titans 를 `pershing` 만으로 돌린 로그를 볼 것. HOLDINGS REPORT 이고 이어짐이
  테퍼처럼 높으면 등록 후보. COMBINATION 이면 줄마다 번호로 퍼싱 몫을 가를 수 있는지 판단.

## 2026-09-28 · Claude · PR #105
종류 글자 줄(CL A·CL C)을 이름 검색으로 찾기
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #104): NCLH·AXTA·HLF 붙음. 남은 에이온(`SHS CL A`)·리버티 C주(`COM CL C`).
- 규칙: OpenFIGI `/v3/search` 로 회사 이름 검색 → 미국 보통주 중 이름 끝 종류 글자가 공시와 같은
  하나만. 꼬리 없는 이름은 유일하고 A주일 때만. 붙인 것도 종가 대조 2%. 검색 장애는 그 줄만 고장.
  되돌려 다섯 가지 모두 검사가 잡는 것 확인. 검색 응답 모양은 짐작 — 거절되면 원본이 로그에 찍힘.
- 넘김: 머지 뒤 Update Titans Prices. 초록불이면 로그에서 G0403H108·G61188127 줄을 볼 것 —
  `AON`/`LBTYK` 로 붙었는지, `class search rejected · raw …` 면 원본을 보고 규칙을 고칠 것.
  빨간불(HTTP 400 등)이면 검색 요청 모양이 틀린 것.

## 2026-09-28 · Claude · PR #104
바우포스트 종가 — 이름 표기 차이 셋
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #103): 토름 붙음. 바우포스트 해외 5종목 짝 없음 — NCLH(OpenFIGI 이름 28자 잘림) ·
  AXTA(SYS/SYSTEMS) · HLF(`COM SHS` 를 보통주로 안 봄) · AON(`SHS CL A`) · LBTY C(`COM CL C`).
- 규칙: 앞부분 3글자 이상 겹치면 같은 낱말, 28자 이상 이름은 끝 낱말 빼고, `COM SHS` 보통주.
  종류 글자 줄(CL A/C)은 그대로 안 붙임. 되돌려 다섯 가지 모두 검사가 잡는 것 확인.
- 넘김: 머지 뒤 Update Titans Prices — NCLH·AXTA·HLF 가 붙는지(빨간불 없음이 정상).
  HLF 원본은 아직 못 봄 — 떨어지면 로그의 `fallback rejected · raw` 줄을 볼 것.

## 2026-09-28 · Claude · PR #103
토름 종가 대조 문턱 0.5% → 2%
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #102): 바우포스트 53분기 · 2022-12-31 부터 14분기에 `unit_by: prev-quarter` · 총액
  끊김 없음($6.11B→…→$5.42B). 종가 작업은 13F 저장보다 먼저 시작돼 바우포스트를 못 봄 —
  Update Titans Prices 를 한 번 더 누르면 됨. 토름은 +1.06%(코펜하겐 종가 환산으로 봄).
- 넘김: 머지 뒤 Update Titans Prices 한 번. `prices/baupost.json` 이 생기고 TRMD 가
  `unpriced` 에서 빠지는지 볼 것. 다음은 애크먼 대신 신고자 정찰.

## 2026-09-28 · Claude · PR #102
클라만(바우포스트) 화면 — 다섯 번째 투자자
- 파일: titans/baupost/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  sitemap.xml · CLAUDE.md · docs/masters-13f.md · 이 일지
- 규칙: 13F 밖(부실채권·부동산·비상장)이 커서 "미국 상장 주식만" 을 글에 적음(숫자 없이).
  천 달러 단위 공시는 수집기 `unit_by` 가 직전 분기 가격으로 가림.
- 넘김: 머지 뒤 Update 13F → Update Titans Prices. 13F 로그에서 2023년 이후 분기에
  `unit_by: prev-quarter` 가 붙는지, 분기 총액이 1000배 튀지 않고 이어지는지 볼 것.
  토름 숫자(PR #101)는 다음 예약 주가 실행 로그에서 확인.

## 2026-09-28 · Claude · PR #101
토름 종가 대조 실패에 숫자를 남김
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 결과(PR #100): 해외 5종목 중 LBTYA·KRSP·XP·ALVO 붙음. TRMD(오크트리 1위)는
  종가 대조에서 떨어짐 — 얼마나 어긋났는지 로그에 없었음. 이제 이유에 종가·공시가·차이를 적음.
- 넘김: 머지 뒤 Update Titans Prices 로그의 `G89479102 TRMD: 알려진 상태 …` 줄에서 차이를 볼 것.
  1~2% 면 코펜하겐 종가 기준일 공산(티커는 맞음), 크면 다른 종목. 그 뒤 판단.
  다음은 애크먼 대신 신고자(PERSHING SQUARE INC., CIK 0002026053) 정찰.

## 2026-09-28 · Claude · PR #100
오크트리 종가 — 짝 없는 11종목
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 규칙: OpenFIGI 이름의 A주 꼬리(`-A`·`CLASS A`)만 뗌. 워런트는 둘째 종류로 안 셈.
  이름으로 붙인 티커는 분기말 종가가 공시 금액÷주식수와 0.5% 안일 때만.
  짝 없음(OpenFIGI 가 답했는데 없음 · 처음 보는 티커 404 · 종가 대조 실패)은
  `prices.json` 의 `unpriced` 에 적고 처음만 빨간불.
- 넘김: 머지 뒤 Update Titans Prices — 한 번은 빨간불(목록을 처음 적는 날)이 정상.
  로그에서 TRMD·LBTYA·XP·KRSP·ALVO 가 `N days` 로 붙었는지, 안 붙었으면
  `fallback rejected · raw` 줄을 볼 것. 그다음 실행이 초록불이어야 한다.

## 2026-09-28 · Claude · PR #99
오크트리 첫 수집의 빨간불 — 텍스트 원본에 붙은 XML 정정
- 파일: scripts/fetch_13f.py · scripts/tests/test_audit_regressions.py · CLAUDE.md · 이 일지
- 규칙: 원본이 pre-xml 인 분기의 XML 정정은 `original-pre-xml` 로 기록하고 초록불.
  원문을 못 받은 것(통신 실패)만 실패.
- 넘김: 머지 뒤 Update 13F → 초록불 확인, 그다음 Update Titans Prices(오크트리 종가).
  다음은 애크먼 대신 신고자(PERSHING SQUARE INC., CIK 0002026053) 정찰.

## 2026-09-28 · Claude · PR #98
막스(오크트리) 화면 — 네 번째 투자자
- 파일: titans/oaktree/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  sitemap.xml · CLAUDE.md · docs/masters-13f.md · 이 일지
- 규칙: 13F 의 옵션·원금은 빼고 주식만 — 소개 글·카드에 적음(숫자 없이).
- 넘김: 머지 뒤 Update 13F → Update Titans Prices. 정정 66건이라 첫 수집에서
  모르는 amendmentType 이 나오면 빨간불 — 그 접수번호를 열어 볼 것.
  다음은 애크먼 대신 신고자(PERSHING SQUARE INC., CIK 0002026053) 정찰.

## 2026-09-28 · Claude · PR #97
ASML 종가 2차 — 실제 OpenFIGI 응답에 맞춤
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 규칙: 이름 비교에서 주식 종류 낱말(NY·REG·REGISTRY·SHS)과 HLDG 를 버림.
  종류는 securityType 'NY Reg Shrs' 로만(securityType2 는 'Depositary Receipt' 라 못 씀).
- 굳힘: 검사가 러너 로그의 원본 응답을 그대로 씀.
- 넘김: 머지 뒤 Update Prices → `N07059210 ASML: N days` 확인.

## 2026-09-28 · Claude · PR #96
ASML 종가 — 해외 종목 우회 규칙이 뉴욕 등록주를 받게
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 규칙: CINS 우회는 한 종류뿐인 본주 표기만(COM·SHS·ORD·N Y REGISTRY SHS·REG SHS·
  NAMEN AKT). 이름 비교에서 HLDG 를 버림. 못 붙이면 OpenFIGI 원본을 로그에 찍음.
- 넘김: 머지 뒤 Update Prices 를 눌러 초록불인지, 로그에 `N07059210 ASML: N days` 가
  찍히는지 확인. 빨간불이면 로그의 `fallback rejected · raw` 줄이 이유다.
  다음은 막스(오크트리) · 애크먼 대신 신고자 정찰.

## 2026-09-28 · Claude · PR #95
테퍼(애팔루사) 화면 · 예전 CIK 를 이어 붙이는 수집
- 파일: titans/appaloosa/index.html(새) · titans/index.html(카드) · data/titans/investors.json ·
  scripts/titans/registry.py · scripts/fetch_13f.py · titans/shared/investor.js(각주 출처) ·
  sitemap.xml · scripts/tests/test_fetch_13f.py · scripts/tests/test_13f_watch.py ·
  CLAUDE.md · docs/masters-13f.md · 이 일지
- 규칙: registry `predecessors` = 예전 CIK. 원문은 낸 법인 폴더에서. 겹치는 분기는 지금 번호.
- 굳힘: since 2013(예전 번호의 텍스트 시대는 안 읽음).
- 넘김: 머지 뒤 Update 13F → Update Prices. 실제 이음매(2015-12-31 → 2016-03-31) 확인.
  다음은 막스(오크트리) · 애크먼 대신 신고자 정찰.

## 2026-09-28 · Claude · PR #94
투자자 목록 /titans/ · 첫 화면 카드 02 를 목록으로 · 목록용 요약 파일
- 파일: titans/index.html · index.html · scripts/publish_titans.py(새) ·
  data/titans/summary.json(새, 봇이 만듦) · titans/shared/investor.js(맨 아래 링크) ·
  .github/workflows/update-13f.yml · .github/workflows/check-titans.yml · sitemap.xml ·
  scripts/tests/test_titans_summary.py(새) · scripts/tests/titans.test.cjs ·
  CLAUDE.md · docs/design-system.md · 이 일지
- 규칙: 목록·첫 화면 숫자는 summary.json 만 읽는다. 이름 표기는 파이썬·JS 두 벌을
  검사가 대조한다. 투자자를 더하면 목록 카드도 한 장.
- 굳힘: 리루 실제 자료 — 2023~24 여섯 분기 천 달러 단위를 unit_by 가 잡음.
- 넘김: 다음은 테퍼(옛 CIK 한 번 이어 붙이기) · 애크먼 대신 신고자 정찰.

## 2026-09-28 · Claude · PR #93
리루(히말라야 캐피털) 화면 · 애크먼 대신 신고자 확인 · 새 투자자 주가 대기
- 파일: titans/himalaya/index.html(새) · data/titans/investors.json · sitemap.xml ·
  scripts/fetch_prices.py · scripts/tests/test_prices.py · scripts/tests/titans.test.cjs ·
  CLAUDE.md · docs/masters-13f.md · 이 일지
- 규칙: 공시·주가 자료는 봇이 받는다(머지 뒤 Update 13F → Update Prices). 모든
  투자자 페이지를 한 검사가 훑는다.
- 굳힘: 정찰 run 36377898009 — 애크먼 2분기는 PERSHING SQUARE INC.(0002026053)가 대신 신고.
- 넘김: 리루 자료가 들어오면 실제 화면을 다시 잴 것. 그다음 `/titans/` 목록 · 테퍼.

## 2026-09-28 · Claude · PR #92
공시마다 금액 단위를 확인 · 애크먼 13F-NT 대신 낸 곳 찾기 · 막스 확정
- 파일: scripts/fetch_13f.py · scripts/probe_titans.py · scripts/tests/test_audit_regressions.py ·
  CLAUDE.md · docs/masters-13f.md · 이 일지
- 규칙: `unit_by()` = 직전 분기 같은 종목 가격과 비교(100배↑ 어긋남 + 10배 안 → 뒤집기),
  아니면 같은 시대 직전 분기 단위, 아니면 날짜. 버크셔 110쌍 그대로(검사).
- 굳힘: 정찰 run 36376757948 — 막스 확정(주식은 13F 의 절반), 애크먼 2분기는 13F-NT.
- 넘김: 머지 뒤 Probe Titans 한 번 → 애크먼 대신 신고한 운용사 이름. 그다음 리루 화면.

## 2026-09-28 · Claude · PR #91
정찰 2차 결과 반영 · 달리오 뺌 · 드러켄밀러 전 종목 · 하워드 막스 정찰
- 파일: scripts/probe_titans.py · .github/workflows/probe-titans.yml · CLAUDE.md ·
  docs/masters-13f.md · 이 일지
- 규칙: run 36375516285. 클라만 CIK 맞음. 테퍼 두 번호 이어짐 확인(같은 CFO 서명,
  34종목·금액 87/85% 이어짐). 드러켄밀러·클라만은 2023년 이후에도 천 달러 단위.
- 굳힘: 두 사람을 넣기 전에 공시마다 금액 단위를 재는 장치가 먼저다.
- 넘김: 머지 뒤 사용자가 Probe Titans 를 다시 누르면 오크트리 숫자와 애크먼의
  최근 13F 계열 제출이 나온다.

## 2026-09-28 · Claude · PR #90
정찰 1차 결과 반영 · 그린블라트→클라만 · 주가 파일을 투자자별로 나눔
- 파일: scripts/fetch_prices.py · titans/berkshire/index.html ·
  data/titans/prices/berkshire.json(새, 봇이 만듦) · .github/workflows/update-prices.yml ·
  .github/workflows/check-titans.yml · scripts/probe_titans.py ·
  .github/workflows/probe-titans.yml · scripts/tests/test_prices.py ·
  scripts/tests/test_13f_watch.py · scripts/tests/titans.test.cjs · CLAUDE.md ·
  docs/masters-13f.md · docs/design-system.md · 이 일지
- 규칙: prices.json 은 봇의 공유 창고, 화면은 `prices/<slug>.json`(그 투자자 최신
  보유만)을 받는다. `fetch_prices.py --publish` 가 받지 않고 다시 만든다.
  정찰 run 36369828081: 여섯 CIK 다 맞음. 그린블라트는 사용자 판단으로 뺌(클라만).
  테퍼는 두 CIK 를 잇는다(옛 번호는 한 번만).
- 굳힘: 드러켄밀러 총액 $0.0B(단위 의심, 확인 전) · 애크먼 2분기 공시 없음 —
  둘 다 등록 전에 확인. 매일 가격 덮어쓰기의 저장소 증가는 거의 0(7판 525KB).
- 넘김: 머지 뒤 사용자가 Probe Titans 를 다시 누르면 클라만 CIK·오닐 이름·
  드러켄밀러 금액÷주식수·테퍼 두 번호의 이어짐(겹치는 종목·금액 몫)이 나온다. 그다음 리루부터 한 명씩.

## 2026-09-28 · Claude · PR #89
대가들의 선택 여덟 명 확정 · 새 후보 여섯 곳 정찰 만듦
- 파일: scripts/probe_titans.py · .github/workflows/probe-titans.yml · CLAUDE.md ·
  docs/masters-13f.md · 이 일지
- 규칙: 갈래별로 고름(가치 버핏·리루 / 공식 그린블라트 / 성장 캐시 우드 / 거시 달리오·
  드러켄밀러 / 행동주의 애크먼 / 역발상 테퍼). 캐시 우드는 마지막. 르네상스·시타델·
  버리·파브라이 뺌. 달리오는 사용자 판단으로 넣음(9-14 의 뺀 이유를 뒤집음).
- 굳힘: 정찰 CIK 는 기억값 — 로그의 회사 이름으로 확인할 것. 두 번째 투자자 전에
  prices.json 을 투자자별로 나눈다.
- 넘김: 사용자가 Actions → Probe Titans 를 눌러야 다음으로 간다.

## 2026-09-26 · Claude · PR #88
첫 화면을 허브로 바꾸고 대시보드를 `/timing/` 으로 옮겼다
- 파일: index.html(새 허브) · timing/index.html(옮긴 대시보드) · sitemap.xml ·
  .github/workflows/update-data.yml · .github/workflows/check.yml ·
  scripts/check_about.py · scripts/tests/dashboard.test.cjs · CLAUDE.md · AGENTS.md ·
  다음에 할 일.md · 이 일지
- 규칙: 되돌릴 자리 `backup/v1.1`(889e1ce)을 먼저 찍었다. 허브 숫자는 방문자 자료에서
  읽고 VIX 는 안 쓴다. 네이버 소유확인 meta 는 뿌리에 있어야 한다.
- 굳힘: 그림 네 장은 사용자가 뺐다 — 코드는 `c7a00aa` 에 있다. 알람봇은 나중에
  한 번에(사용자). 토요일 `splitsFrom` 확인 끝(29/29, AXP·MCO 옛 분할 실림).
- 넘김: 머지 뒤 사용자가 Search Console 에 사이트맵 재제출·`/`·`/timing/` 색인 요청.
  허브용 공유 카드(og)는 아직 대시보드 것을 쓴다.

## 2026-09-23 · Claude · PR #84
연차보고서 대조는 **불가** 확정 — 여덟 해가 전부 업종별. 추정은 추정으로 둔다
- 파일: scripts/probe_annual.py · CLAUDE.md · 이 일지
- 규칙(실측, run 35883986339 · 10-K 8해 · 파일 81개 · 실패 0):
  **2018~2025 여덟 해 모두** 취득원가 표의 행이 `Banks, insurance and finance /
  Consumer products / Commercial, industrial and other` 셋뿐이다. 옛 공시에도
  **종목별 취득원가는 없다.** 서식 목록에 `ARS` 도 없다(다만 그때 상위 18개만
  찍어 확정은 아님 — 자르는 것은 이번에 고쳤다).
- 굳힘: **여기서 멈춘다.** 미리 정해 둔 멈출 자리이고, 화면의 추정 매수가는
  **추정으로 둔다.** *"연차보고서로 우리 계산을 검증한다"* 를 다시 계획에 넣지 말 것.
  대신 **종목별 시가는 해마다 적힌다**("상위 5개 … Apple Inc. – $73.7 billion").
  그것으로 우리 13F 값을 대조했다 — 5개 연말 × 5종목 25칸, **2023년은 반올림까지
  일치**, 나머지는 최대 6.5%이고 **어긋남이 한 방향**(우리가 늘 같거나 작음).
  가설은 자회사가 따로 내는 13F 이지만 **확인한 사실이 아니다.**
  전체 취득원가 총액 8년치도 로그에 있다(2018 102,867 … 2025 85,389 백만$).
- 넘김: "정기 검사 + 알림"은 **대상이 바뀌었다** — 매수가가 아니라 **보유 금액**을
  해마다 XBRL 로 대조하는 것. 만들지 말지는 사용자 판단. 한 방향 어긋남의 원인도
  안 밝혀졌다. 토요일(09-26) `splitsFrom` 확인은 그대로 남아 있다.

## 2026-09-23 · Claude · PR #83
연차보고서에 **종목별 취득원가가 없다** — 정찰 2차의 답. 3차로 옛 10-K·주주 서한을 본다
- 파일: scripts/probe_annual.py · .github/workflows/probe-annual.yml ·
  CLAUDE.md · 이 일지
- 규칙(실측, run 35882366178 · 23파일 전부 받음): 취득원가 표
  `Investments in equity securities (Detail)` 의 **행은 업종이다** —
  `us-gaap_EquitySecuritiesByIndustryAxis` · `Banks, insurance and finance
  [Member]`. 10-K(R69)도 10-Q(R59)도 같다. 종목 이름은 **묶음으로만** 나오고
  (`brka_Alphabet…AndCocaColaCompanyMember`) 그 묶음에 붙는 값은 취득원가가
  아니라 **시가 비중**(상위 5개 66%)이다 — 13F 로 이미 아는 값이라 검증이 안 된다.
- 굳힘: **이 저장소의 전제 하나가 틀렸다.** *"버크셔는 연차보고서로 우리 계산을
  검증할 수 있어서 첫 번째로 골랐다"* 는 지금 공시 기준으로 사실이 아니다.
  CLAUDE.md 세 곳에 정정을 달았다(1274·1352행·9-3). **다시 그 전제로 계획을
  세우지 말 것.** 범위 차이도 크다 — 10-K 의 equity securities 에는 지분법
  (크래프트하인츠·옥시덴탈)이 빠지고 13F 에 없는 일본 상사가 들어 있다.
  XBRL 태그라는 점은 그대로 사실이다(읽을 것만 있으면 자동 대조는 튼튼하다).
- 넘김: **3차 정찰을 눌러야 한다** — 10-K 여덟 해를 `--light` 로(10MB 본문 건너뜀)
  훑어 옛 공시에 종목별 취득원가가 있었는지 보고, 제출 목록의 서식 census 로
  **주주 서한(ARS)** 유무를 공짜로 확인한다. **둘 다 빈손이면 거기서 멈추고**
  *"연차보고서로 종목별 대조는 불가능"* 을 적고 추정을 추정으로 둔다.
  토요일(09-26) `splitsFrom` 확인도 남아 있다.

## 2026-09-23 · Claude · PR #82
연차보고서 정찰 1차 결과 반영 — XBRL 태그는 확인, 표는 내가 로그를 잘라 놓쳤다
- 파일: scripts/probe_annual.py · .github/workflows/probe-annual.yml ·
  CLAUDE.md · 이 일지
- 규칙(실측, run 35881516841): **연차보고서 취득원가는 XBRL 로 태그돼 있다** —
  `FilingSummary.xml` 에 낱장 146개, 그중 `Investments in equity securities`
  (10-K R15 · 10-Q R14). **10-Q 에도 같은 주석이 있다** → 분기마다 잴 수 있을
  공산이 크다(안의 표는 아직 못 봄). 본문은 10-K 10.4MB · 표 120개.
- 굳힘(내가 만든 함정 셋, 전부 고침): ① **버크셔 표는 칸 사이에 빈 칸을 잔뜩
  끼운다** — 줄이 400자를 넘어 통째로 빠졌다. 이어지는 칸 경계를 하나로 뭉개고
  제한을 1,200자로. ② **이름 목록을 잘라 찍지 말 것** — 27개 중 12개만 찍어
  `(Details)` 낱장이 목록에서 사라졌다. ③ **`Cybersecurity` 가 `securit` 에
  걸린다** — 받아 볼 여섯 칸 중 한 칸을 잡아먹었다. 그리고 **낱장은 앞머리만
  찍으면 주석 설명 문단에서 끝난다** — 보유 종목 이름이 걸린 줄을 따로 모은다.
  칸 경계 문자는 **이스케이프가 아니라 실제 글자로** 넣었다(8번의 `\25B8`).
- 넘김: **사용자가 Probe Annual 을 한 번 더 눌러야** A(표가 어디 있나)와
  D(애플이 실리나)의 답이 나온다. 그 로그를 보고 대조 코드·주기·경고/오류
  문턱을 정한다. 토요일(09-26) 첫 전체 재수집의 `splitsFrom` 확인도 남아 있다.

## 2026-09-23 · Claude · PR #81
연차보고서 취득원가 정찰 — 추정 매수가를 바깥 자료와 처음 맞춰 보려는 준비
- 파일: scripts/probe_annual.py · .github/workflows/probe-annual.yml ·
  CLAUDE.md · 이 일지
- 규칙: **정찰은 파서가 아니다.** 받아서 재고 원본을 남길 뿐이고, 걸린 줄은
  숫자를 뽑지 않고 **통째로** 찍는다(열·단위·연도는 사람이 봐야 한다).
  XBRL 태그 여부는 `FilingSummary.xml` 의 낱장 목록으로 본다 — 태그 이름을
  짐작해 `companyconcept` 를 찌르지 않는다. 찾을 종목 이름은 **자료에서**
  뽑는다(최신 분기 보유의 첫 낱말). **"찾는 표가 없더라"는 빨간불이 아니다** —
  하나도 못 받았을 때만 실패. 아티팩트를 개발 환경에서 못 받으므로 **핵심은
  로그에도 찍는다**(probe_sec.py 와 같은 이유).
- 굳힘: 대조 대상은 **애플**이 최적이다(2016년부터 사서 전 구간이 우리 자료
  안). 아멕스·코카콜라는 1998년 이전 매수라 **대조 자체가 안 된다** —
  `집계 전부터 보유` 로 비워 두는 그 자리다. stockcircle 과 0.1% 맞은 것은
  **검증이 아니다**(저쪽도 같은 방법). 알림은 **새로 만들지 않는다** —
  워크플로 실패 → notify.py → 텔레그램이 이미 있다.
- 넘김: **사용자가 Actions → Probe Annual 을 눌러야** 다음이 있다. 그 로그를
  보고 (가) 대조 코드 (나) 주기 (다) 경고/오류 문턱을 정한다. 정기 검사와
  텔레그램 알림은 **그 뒤**다 — 무엇을 읽는지 모르는 채로 예약을 만들 수 없다.
  토요일(09-26) 첫 전체 재수집에서 `splitsFrom` 확인도 아직 남아 있다.

## 2026-09-23 · Claude · PR #80
팔린 종목을 방문자 파일에 안 쌓는다 (사용자 판단) · 평가 금액 칸의 뜻을 문서에 남김
- 파일: scripts/fetch_prices.py · scripts/tests/test_prices.py · CLAUDE.md · 이 일지
- 규칙: `prices.json` 에는 **이번 분기 보유만** 남긴다(`series = dict(saved)` →
  `{c: saved[c] for c in required if c in saved}`). 화면이 읽는 것이 그것뿐이고,
  그대로 두면 버크셔만 18MB·8명이면 73MB 가 된다(실측). 버리는 값은 **재진입 때
  한 번 다시 받는 것**뿐이다 — 28년에 37번, 요청 1번·74KB, 게다가 새 종목이
  들어올 때와 **같은 길**이라 분할·분사도 그 한 번에 따라온다.
  **창고를 봇 전용 파일로 가르지 않았다** — 두 벌이 되면 갈라진다.
  `main()` 에 **공시책이 하나도 없으면 멈추는 가드** — 없으면 위 규칙이 파일을
  통째로 비운다.
- 굳힘: 실패한 종목은 옛 값을 그대로 지킨다(버리는 것은 *목록에 없는* 종목뿐).
  **검사가 `main()` 을 부를 때는 `OUT` 을 임시 폴더로 갈아끼운다** — 가드를
  되돌려 확인하다가 **저장소의 `prices.json` 을 실제로 비웠다**(화면 44건 중
  7건이 무너져서 알았고 `git checkout` 으로 되돌림).
  분기별 보유 변화 표의 `평가 금액` 은 **곱이 맞는 쪽**(보유×가격)으로 둔다 —
  EDGAR 와 4.4% 어긋나는 줄은 **제퍼리스 진입 1줄**뿐이다(전에 적어 둔
  `레나B 9분기 4.6~5.2%` 는 틀린 값이라 재서 고쳤다).
- 넘김: 토요일(09-26) 첫 전체 재수집에서 `prices.json` 에 `splitsFrom` 이 붙고
  옛 분할이 실리는지 확인할 것. 버크셔 연차보고서로 추정 매수가 대조는 아직.
  검사 3건 추가(파이썬 57 · 화면 44), 되돌려 2/2 잡힘.

## 2026-09-23 · Claude · PR #79
분할 원칙 — 깊이는 공시가 정하고, 가격은 사건 전부를 따른다 (사용자가 원칙 지정)
- 파일: scripts/fetch_prices.py · titans/shared/investor.js · 검사 아홉 · CLAUDE.md · 이 일지
- 규칙: 깊이 = **그 종목이 처음 공시에 나온 분기**(15년 창보다 늦게 잡지 않음).
  화면은 붙어 있는 두 공시 사이만 묻는다. 더 옛날 투자자가 들어오면 `splitsFrom`
  비교로 **저절로 다시 판다**. **야후 `splits` 는 "종가를 이만큼 나눠 놨다"는
  기록**이라 13F 값에 같은 것을 적용하면 두 자료가 같은 자가 된다(465분기 전부
  일치). 책을 둘로: `days`=진짜 분할(주식수+가격) · `adj`=모든 사건(가격만).
  **평균단가는 `fs/fp` 배** — 인적분할은 주식수가 안 변해 원가만 내려간다.
- 굳힘: 26줄 중 움직인 것은 **제퍼리스 하나**(평균단가 29.50→28.20 · +69.4→+77.2%),
  주식수·증감은 전부 그대로. 레나는 A·B 배수가 달라 기존 규칙이 거른다.
  검사 9건 추가(화면 44 · 파이썬 54), **되돌려 7/7 잡힘**(처음엔 셋이 안 잡혀
  검사를 세 개 더 만듦).
- 넘김: **`prices.json` 은 방문자가 받는 파일인데 팔린 종목이 쌓인다** —
  지금 2.2MB, 버크셔 전체 18MB, 8명이면 73MB(실측). 창고를 가르든 버리든
  정해야 한다. 사용자가 "보관"으로 정한 자리라 숫자만 알리고 안 건드렸다.
  분기별 보유 변화 표의 `평가 금액` 은 인적분할 9분기에서 공시와 4.6~5.2% 어긋난다.

---

## 2026-09-23 · Claude · PR #79
분할 기록을 상장 때까지 넓힘 — 정찰의 빨간불이 답이었다 (사용자가 정찰 실행)
- 파일: scripts/fetch_prices.py · titans/shared/investor.js ·
  scripts/probe_splits.py · 검사 넷 · CLAUDE.md · 이 일지
- 규칙: **월봉으로 싸게 받지 않는다** — AXP 1983-02-11 4:3 이 월봉 응답에만
  빠져 있었다. 일봉으로 받고 **창 밖 옛 바는 버린다**(`DEEP=1970-01-01`,
  저장은 15년 그대로라 파일이 안 커진다). 덮인 구간의 기준은 가격 시작일이
  아니라 **분할을 훑은 날**(`splitsFrom`) — 표식 없는 옛 파일은 예전 그대로다.
  **옛 바까지 세면 반쪽 응답 그물이 헐거워진다**(내가 연 구멍, 검사로 닫음).
  답이 나온 질문은 더 이상 빨간불이 아니다 — 정찰은 **못 받았을 때만** 실패.
- 규칙(사용자 지적 — "로드가 세게 걸리는 거 아냐?"): **상장 때부터는 종목마다
  한 번만 훑는다.** 요청 수는 29번 그대로이고 받는 양만 10.8→33MB 인데, 옛
  분할은 변하지 않으므로 매주 다시 받는 것은 낭비다. 이미 훑은 종목은 15년
  창만 받고 **창 밖 분할은 책에서 되살린다**(안 하면 그 주에 지워진다).
  티커가 바뀌면 표식을 물려받지 않는다.
- 굳힘: 스핀오프가 새 자료에서도 섞여 왔고(AXP 1994·2005 — **2005 는 공시
  구간 안**) 기약분수 거름망이 다섯 건 전부 버렸다. 봇이 돈 뒤의 파일을
  흉내 내어 26종목을 재니 **변화 0건**(애플 +631% 그대로). 검사 6건 추가
  (화면 40 · 파이썬 51), **되돌려 6/6 잡힘**.
- 넘김: **머지돼도 봇이 한 번 돌기 전까지 화면은 안 바뀐다.** 토요일 전체
  재수집에서 `prices.json` 에 `splitsFrom` 이 붙는지 확인할 것. 야후는
  개발 환경에서 막혀 있어 수집기는 흉내 응답으로만 쟀다.

---

## 2026-09-23 · Claude · PR #78
분할을 추측 대신 진짜 기록으로 — 야후 splits 는 분할 목록이 아니었다 (사용자 지적)
- 파일: titans/shared/investor.js · scripts/probe_splits.py ·
  .github/workflows/probe-splits.yml · 검사 · CLAUDE.md · 이 일지
- 규칙: **없는 것을 만들기 전에 저장소부터 뒤진다** — `prices.json` 에 진짜 분할이
  이미 들어 있었고 화면이 안 읽고 있었을 뿐이다. **야후 `splits` 는 '주가를
  보정해야 하는 사건' 목록이라 스핀오프가 섞여 있다**(제퍼리스 2023-01-17
  `1046:1000` — 주식수는 433,558주 그대로). **기약분수로 줄여 작은 정수만 받는다.**
  **모르는 구간은 1 이 아니라 `undefined`** 로 답해 추측기로 넘긴다.
- 굳힘: 저장된 21건 중 9건만 받고 12건 버림. 역분할(1:10)도 이제 잡힌다.
  26종목 결과는 추측 경로와 **글자까지 같음**. 검사 3건 추가(39건),
  되살려 3/3 잡힘. 커버 시작일 초기값을 `"9999"` 로 둬서 **기능이 안 켜지던
  버그**를 스스로 냈다 — 새 길로 갔을 때 값이 달라지는 것을 실제로 봐야 한다.
- 넘김: **2011-09 이전은 아직 추측이다**(아멕스 3:1 2000 · 무디스 2:1 2005).
  닫으려면 수집기 창을 넓혀야 하는데 야후가 개발 환경에서 막혀 있다.
  **사용자가 Actions → Probe Splits 를 한 번 눌러야** 다음이 열린다.

---
