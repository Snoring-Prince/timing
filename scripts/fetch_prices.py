#!/usr/bin/env python3
"""Shared daily closing-price cache for all 13F books; no visitor-side provider calls.

Yahoo quote.close is split-adjusted, not dividend-adjusted. The public chart
endpoint is unofficial; accessibility does not establish redistribution rights.
OpenFIGI resolves exact CUSIPs (logo name matching is unsuitable for prices).
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import sys
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_tickers import norm  # noqa: E402
from publish_titans import title  # noqa: E402
from titans import registry  # noqa: E402
from titans.registry import books, is_share  # noqa: E402

OUT = ROOT / "data/titans/prices.json"
# 방문자는 공유 창고(OUT)가 아니라 **자기 투자자의 몫**만 받는다.
# 창고는 봇이 쓰는 것이다 — 같은 종목을 여러 투자자가 들고 있어도 한 번만
# 받고, 분할을 한 번만 훑는다. 투자자 몫은 그 창고에서 잘라 낸 것이라 손으로
# 고치지 않는다(대시보드의 `data/dashboard/` 와 같은 요령).
PER = ROOT / "data/titans/prices"
# 거래가 멈춘 종목이 새로 생겼을 때 남기는 쪽지. 워크플로가 '오류'가 아니라 '안내'로 보낸다.
STOPPED_ALERT = ROOT / "stopped-alert.txt"
# 멈춘 종목의 이유 문구 — 뒤에 마지막 거래일이 붙는다. 이 문구로 소식과 고장을 가르고,
# 저장된 문구와 견줘 같은 종목인지도 보므로 **여기 한 곳에만** 적는다.
STOPPED = "price source shows no trade since "
UTC = dt.timezone.utc
NY = ZoneInfo("America/New_York")
# 가격은 15년치만 저장하지만 **분할은 그 종목이 공시에 처음 나온 분기까지**
# 훑는다. 화면은 붙어 있는 두 공시 사이만 묻고(`realSplit(key, QS[i-1], QS[i])`),
# 그 종목을 들고 있기 시작한 분기보다 옛 분할은 물어볼 일이 아예 없다.
# 월봉으로 싸게 받을 수는 없다 — 정찰(2026-09-23)에서 AXP 1983-02-11 4:3 이
# 월봉 응답에만 빠져 있었다. 그래서 일봉으로 받고 창 밖의 옛 바는 버린다.


def from_epoch(stamp):
    # Windows fromtimestamp() rejects some pre-1970 IPO timestamps.
    return dt.datetime(1970, 1, 1, tzinfo=UTC)+dt.timedelta(seconds=stamp)


def years_before(day, years=15):
    try:
        return day.replace(year=day.year-years)
    except ValueError:
        return day.replace(year=day.year-years, day=28)


def request(url, payload=None):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=40) as res:
                return json.load(res)
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2 or getattr(exc, "code", None) == 404:
                raise
            time.sleep(backoff(exc, attempt))


def backoff(exc, attempt):
    """다시 묻기 전에 쉴 시간. **429(너무 잦음)는 분 단위 제한**이라 5·10초로는 안 풀린다 —
    OpenFIGI 이름 검색이 세 번째에 429 로 떨어졌다(2026-09-29 러너, JBS). 서버가
    `Retry-After` 를 주면 그만큼(최대 2분), 없으면 60초를 쉰다."""
    if getattr(exc, "code", None) == 429:
        try:
            return min(120, max(1, int((exc.headers or {}).get("Retry-After", ""))))
        except (TypeError, ValueError):
            return 60
    return 5*(attempt+1)


def first_seen(books):
    """종목마다 **처음 공시에 나온 분기** — 분할을 얼마나 깊이 훑을지 정한다."""
    seen = {}
    for book in books:
        for quarter in book.get("quarters", []):
            for h in quarter["holdings"]:
                if is_share(h) and seen.get(h["cusip"], "9999") > quarter["period"]:
                    seen[h["cusip"]] = quarter["period"]
    return seen


def required_cusips(books):
    """Cache every current share class; a new investor reuses the same CUSIP."""
    required = {}
    for book in books:
        quarters = book.get("quarters", [])
        if not quarters:
            continue
        latest = max(quarters, key=lambda q: q["period"])
        for h in latest["holdings"]:
            if is_share(h) and h.get("shares", 0) > 0 and h.get("value", 0) > 0:
                required[h["cusip"]] = {"name": h["name"], "class": h.get("class", "")}
    return required


def marks(books):
    """종목마다 **가장 최근 공시의 분기말 가격**(금액 ÷ 주식수)과 그 날짜.

    번호로 짝을 못 찾아 이름으로 붙인 티커를 확인하는 자다. 이미 붙어 있는
    102종목을 재 보니 99개는 공시 금액 ÷ 주식수와 그날 종가가 소수 여섯째
    자리까지 같았고, 가장 먼 것도 0.73% 였다(2026-09-28).

    그래서 문턱은 2% 다. 처음엔 0.5% 였는데 토름(TRMD)이 +1.06% 로 떨어졌다 —
    코펜하겐에도 상장된 회사라 공시가 그쪽 종가를 달러로 바꿔 적은 것으로
    보인다. 엉뚱한 종목이면 보통 이보다 훨씬 벌어지고, 같은 회사의 다른 보통주
    (A·C)는 이 자가 아니라 '보통주가 둘이면 안 붙인다' 규칙이 막는다."""
    got = {}
    for book in books:
        quarters = book.get("quarters", [])
        if not quarters:
            continue
        latest = max(quarters, key=lambda q: q["period"])
        for h in latest["holdings"]:
            if is_share(h) and h.get("shares", 0) > 0 and h.get("value", 0) > 0:
                if got.get(h["cusip"], ("",))[0] < latest["period"]:
                    got[h["cusip"]] = (latest["period"], h["value"]/h["shares"])
    return got


def mark_close(values, splits, mark):
    """공시 분기말에 가장 가까운 종가(그 뒤 분할만큼 되돌림)와 그 날짜. 없으면 None."""
    day, _ = mark
    near = [(d, v) for d, v in values if d <= day]
    if not near or (dt.date.fromisoformat(day)-dt.date.fromisoformat(near[-1][0])).days > 5:
        return None
    close = near[-1][1]
    for when, ratio in splits.items():
        if near[-1][0] < when:
            num, den = (float(x) for x in ratio.split(":"))
            close *= num/den
    return near[-1][0], close


# 이미 그 티커로 종가를 받아 온 짝을 토요일에 다시 잴 때의 자(`collect` 의 설명 참고).
SETTLED = .10


def mark_matches(values, splits, mark, tolerance=.02):
    """분기말 종가(그 뒤 분할만큼 되돌림)가 공시의 금액 ÷ 주식수와 맞는가."""
    got = mark_close(values, splits, mark)
    return bool(got) and abs(got[1]/mark[1]-1) <= tolerance


def align_splits(values, splits, smallest=5, tolerance=1.35):
    """야후가 분할을 **기록해 놓고 그 앞 가격은 안 고쳐** 보낼 때가 있다.

    ENLV 2026-10-27 1:16 병합 — 기록에는 올라왔는데 그 전 종가가 병합 전 값 그대로
    와서, 평일 갱신이 열흘치를 덮으며 차트에 가짜 −94%·+1,380% 가 생겼고 토요일
    전체 확인은 공시 가격과 16배 어긋났다(2026-10-28~31). 고치지 않은 역사는 분할
    날 근처에 **하루에 꼭 분할 배수만큼의 절벽**이 있다. 그러면 그 앞 종가에 배수를
    곱해 나머지와 같은 기준으로 맞춘다. 하루에 다섯 배 넘게 뛰거나 빠지는 시세는
    분할 말고는 없다고 보고 그보다 작은 분할(2:1·3:2)은 건드리지 않는다 — 그만한
    하루 등락은 실제로 있다. 절벽이 없으면(정상) 한 값도 안 바뀐다.

    **그 앞에 반대 방향 절벽이 있으면 손대지 않는다.** 앞 역사 전체가 아니라 며칠만
    빈 '섬'이다 — SKE 는 2017-10-20~24 사흘만 10분의 1 값이고(야후 원본) 그 앞은
    멀쩡하다. 이 규칙 없이 돌렸더니 그 앞 6년치를 10배로 키울 뻔했다(저장된 373종목에
    돌려 보다 잡음). 저장본처럼 이미 섞인 자료도 같은 모양이라 여기서 건드리지 않고,
    basis_shift 가 전체를 다시 받게 한다."""
    days, closes, notes = [d for d, _ in values], [c for _, c in values], []
    for when, ratio in sorted(splits.items()):
        num, den = (float(x) for x in ratio.split(":"))
        if num <= 0 or den <= 0:
            continue
        jump = den/num          # 안 고친 역사에서 분할 날 종가가 뛰는 배수
        if max(jump, 1/jump) < smallest:
            continue
        lo = (dt.date.fromisoformat(when)-dt.timedelta(days=7)).isoformat()
        hi = (dt.date.fromisoformat(when)+dt.timedelta(days=7)).isoformat()
        # 기록된 날짜와 실제 절벽이 하루 이틀 어긋난다(ENLV 기록 10-27 · 절벽 10-23→10-26).
        near = [(abs(math.log(closes[i+1]/closes[i]/jump)), i) for i in range(len(days)-1)
                if lo <= days[i] and days[i+1] <= hi]
        miss, cut = min(near, default=(math.inf, -1))
        island = any(abs(math.log(closes[i+1]/closes[i]*jump)) <= math.log(tolerance) for i in range(cut))
        if miss <= math.log(tolerance) and not island:
            closes[:cut+1] = [round(c*jump, 4) for c in closes[:cut+1]]
            notes.append(f"history was not adjusted for the {when} {ratio} split — "
                         f"closes up to {days[cut]} ×{jump:g}")
    return list(zip(days, closes)), notes


def basis_shift(saved, values, tolerance=1.25):
    """평일에 다시 받은 열흘이 저장된 종가와 **다른 기준**인가. 몇 센트 정정은
    덮어써도 되지만, 같은 날 값이 25% 넘게 다르면 정정이 아니라 기준이 바뀐 것이다.
    그대로 덮으면 15년 중 열흘만 다른 기준이 된다(ENLV 2026-10-28)."""
    old = dict(saved or [])
    for day, close in values:
        if old.get(day) and not 1/tolerance <= close/old[day] <= tolerance:
            return day, old[day], close
    return None


class Unpriced(ValueError):
    """고장이 아니라 **답이 '없다'로 온 것** — 번호로도 이름으로도 짝이 없거나,
    시세 쪽이 그 티커를 모른다. 매일 빨간불로 울리면 진짜 고장이 묻히므로
    처음 볼 때 한 번만 울리고 목록(`unpriced`)에 적는다. 그 줄은 화면에서
    분기말 가격으로만 그린다."""


class EmptyChart(ValueError):
    """시세 쪽이 그 기호에 가격을 **하나도** 안 갖고 있다는 빈 응답(HTTP 200).

    2026-11-03 STKL(SunOpta): 4주 동안 404 이던 기호가 이 모양으로 바뀌었다(러너 원문) —
    종가 칸이 아예 없고(`timestamp` 없음 · `quote:[{}]`), 통화·상장일·마지막 거래
    시각이 전부 null 이다. 404 와 같은 말이라 같은 길로 보낸다. 통화가 비었다고
    '기호/통화 불일치'로 읽으면 처음 보는 고장처럼 **매일** 빨간불이 된다."""


class Halted(ValueError):
    """시세 쪽이 그 종목의 **마지막 거래를 일주일도 더 전으로** 적는다 — 거래가 멈춘 종목.

    2026-11-14 ROKU: 응답의 `regularMarketTime` 이 11-06 이고 그 뒤 바는 종가가 비어 있었다.
    같은 날 OpenFIGI 도 그 번호를 몰랐다(러너 원문 · 정찰 43700981942). 상장 폐지나 긴 거래
    정지라 다음 13F 가 그 종목을 뺄 때까지 매일 같은 답이 온다. 그래서 처음 볼 때 **안내로**
    한 번만 보내고 알려진 상태로 둔다. 받아 둔 종가는 그대로 남아 마지막 거래일까지 그린다.
    시세 쪽이 **지금도 거래 중이라고 적는데** 종가가 비는 것(2026-10 ET)은 여기 안 든다 —
    그건 자료 고장이라 예전처럼 매번 빨간불이다."""
    def __init__(self, ticker, since):
        super().__init__(f"{ticker}: price source shows no trade since {since}")
        self.since = since


class Truncated(ValueError):
    """15년을 달라고 했는데 이력이 잘려 왔다. `traded` 는 시세 쪽이 적은 마지막 거래일.

    두 경우가 같은 모양으로 온다. **거래 중인 종목**의 이력이 잘린 것은 자료 고장이라
    (2026-10 ET) 매번 빨간불이고, **거래가 멈춘 종목**은 시세 쪽이 멈춘 직후부터 일봉을
    한두 개만 준다(ROKU·PSNL·IRDM·BTAIQ 넷 다). 가르는 자는 collect() 끝에 있다."""
    def __init__(self, message, traded):
        super().__init__(message)
        self.traded = traded


def last_trade(payload):
    """시세 쪽이 적은 **마지막 거래일**(뉴욕 날짜). 바(bar)의 날짜가 아니다 — 멈춘 뒤에도
    같은 값으로 채운 바가 며칠 더 온다(PSNL: 마지막 거래 11-30 · 바 12-02~04)."""
    stamp = payload["chart"]["result"][0]["meta"].get("regularMarketTime")
    if isinstance(stamp, bool) or not isinstance(stamp, (int, float)):
        return None
    return from_epoch(int(stamp)).astimezone(NY).date()


def resolve(cusips, required, known, unverified=None, outage=None):
    result = {}
    for offset in range(0, len(cusips), 10):
        batch = cusips[offset:offset+10]
        rows = request("https://api.openfigi.com/v3/mapping", [
            {"idType": "ID_CUSIP", "idValue": c, "exchCode": "US"} for c in batch])
        if not isinstance(rows, list) or len(rows) != len(batch):
            raise ValueError("OpenFIGI response size mismatch")
        for c, row in zip(batch, rows):
            candidates = {r["ticker"] for r in row.get("data", [])
                          if r.get("marketSector") == "Equity" and r.get("exchCode") == "US" and r.get("ticker")}
            if len(candidates) == 1:
                result[c] = candidates.pop().replace("/", "-").replace(".", "-")
            elif c[0].isdigit():
                # 미국 번호인데 짝이 하나로 안 나왔다 — 왜인지 원본을 남긴다(테바 ADR, 2026-09-28).
                print(f"{c}: exact mapping gave {sorted(candidates) or 'nothing'} · raw "
                      f"{json.dumps(row, ensure_ascii=False)[:600]}", flush=True)
        if offset+10 < len(cusips):
            time.sleep(3)
    # CINS mapping is absent for some foreign issuers. An old logo ticker is
    # usable only for the sole plain ordinary class and a verified US share
    # issuer match. Never apply this fallback to A/B/C, preferred or ADR classes.
    # 같은 회사의 워런트(`WARRANT`)는 주식 종류가 아니다. 주식과 워런트를 같이
    # 들고 있어도 보통주가 하나뿐이면 가릴 것이 없다(오크트리 Rice·Alvotech).
    for cusip in cusips:
        identity = required[cusip]
        issuer_classes = [c for c in required if c[:6] == cusip[:6]
                          and PLAIN.fullmatch(required[c]["class"].upper().strip())]
        if cusip in result or cusip[0].isdigit() or len(issuer_classes) != 1 or not PLAIN.fullmatch(identity["class"].upper().strip()):
            continue
        ticker = known.get(cusip)
        if not ticker:
            continue
        rows = request("https://api.openfigi.com/v3/mapping", [
            {"idType": "TICKER", "idValue": ticker, "exchCode": "US"}])
        data = rows[0].get("data", []) if isinstance(rows, list) and rows else []
        candidates = [r for r in data if r.get("ticker") == ticker
                      and r.get("securityType") in SHARE_TYPES
                      and same_issuer(r.get("name", ""), identity["name"])]
        if candidates and len({r.get("shareClassFIGI") for r in candidates}) == 1:
            result[cusip] = ticker
            # 이름으로 붙인 것은 종가를 받은 뒤 분기말 가격으로 한 번 더 잰다.
            if unverified is not None:
                unverified.add(cusip)
        else:
            # 왜 못 붙였는지 **원본을 찍는다.** 개발 환경에서 OpenFIGI 가 막혀 있어
            # 응답 모양을 짐작으로 맞춘 자리다(9-3 — gzip·OpenFIGI 때 두 번 틀림).
            print(f"{cusip} {ticker}: fallback rejected · raw {json.dumps(rows, ensure_ascii=False)[:600]}", flush=True)
    # 종류 글자가 적힌 해외 주식(에이온 `SHS CL A` · 리버티글로벌 `COM CL C`).
    # 위의 옛 티커는 회사 이름으로 찾은 로고용이라 A·C 를 못 가린다 — 리버티 C주
    # 칸에는 LBTYA 가 적혀 있다. 그래서 OpenFIGI 이름 검색으로 그 회사의 미국
    # 보통주를 모두 받고, 이름 끝 종류 글자가 공시와 **같은 것 하나**만 받는다.
    # 이렇게 붙인 것도 종가 대조를 한 번 더 거친다.
    searched = False
    for cusip in cusips:
        identity = required[cusip]
        letter = CLASS_LETTER.fullmatch(identity["class"].upper().strip())
        if cusip in result or cusip[0].isdigit() or not letter:
            continue
        if searched:
            time.sleep(13)   # 이름 검색은 열쇠 없이 분당 몇 번뿐이다
        searched = True
        try:
            found = request("https://api.openfigi.com/v3/search",
                            {"query": identity["name"], "exchCode": "US", "marketSecDes": "Equity"})
        except Exception as exc:
            # 검색이 막힌 날은 그 줄만 고장으로 적는다 — 이미 찾은 다른 짝까지 잃지 않게.
            if outage is None:
                raise
            outage.add(cusip)
            print(f"{cusip}: class search failed ({exc})", flush=True)
            continue
        ticker = pick_class(found.get("data", []) if isinstance(found, dict) else [],
                            identity["name"], letter.group(1))
        if ticker:
            result[cusip] = ticker
            if unverified is not None:
                unverified.add(cusip)
        else:
            # 응답 모양을 아직 본 적이 없다 — 원본을 찍고 사람이 본다.
            print(f"{cusip} {identity['class']}: class search rejected · raw "
                  f"{json.dumps(found, ensure_ascii=False)[:1500]}", flush=True)
    return result


# 공시의 종류 칸에서 종류 글자 하나: `CL A`, `SHS CL A`, `COM CL C`, `ORD SHS CL A`.
# 글자 **뒤에** 주식 낱말이 오는 공시도 있다(듀케인 2026-06-30 러너 실측):
# `CL A COM`(BBB Foods) · `CL A ORD SHS`(Bitdeer) · `CL A SHS`(JBS).
CLASS_LETTER = re.compile(r"(?:(?:COM(?:MON)?|ORD(?:INARY)?)\s+)?(?:SHS\s+)?CL(?:ASS)?\s+([A-Z])"
                          r"(?:\s+(?:(?:COM(?:MON)?|ORD(?:INARY)?)(?:\s+SHS)?|SHS))?")


def pick_class(rows, filed, letter):
    """이름 검색 결과에서 공시와 같은 회사·같은 종류의 티커 하나. 못 가리면 None.

    OpenFIGI 는 종류를 이름 끝에 단다: `LIBERTY GLOBAL LTD-A`, `XP INC - CLASS A`
    (러너 실측). 그 글자가 공시의 글자와 같은 것만 받는다. 종류 꼬리가 없는
    이름은 그 회사의 미국 보통주가 **그것 하나뿐이고** 공시가 A주일 때만 받는다 —
    미국에 한 종류만 상장한 회사(에이온으로 보임, 짐작)가 그 모양일 수 있다."""
    shares = [r for r in rows if r.get("exchCode") == "US" and r.get("securityType") in SHARE_TYPES
              and r.get("ticker") and " " not in r["ticker"]]
    tagged, plain = [], []
    for r in shares:
        words = name_words(r.get("name", ""))
        if len(words) >= 2 and len(words[-1]) == 1:
            if same_issuer(" ".join(words[:-1]), filed):
                tagged.append((words[-1], r))
        elif same_issuer(r.get("name", ""), filed):
            plain.append(r)
    hit = {r["ticker"] for tail, r in tagged if tail == letter}
    if len(hit) == 1:
        return hit.pop().replace("/", "-").replace(".", "-")
    if not tagged and letter == "A" and len({r["ticker"] for r in plain}) == 1:
        return plain[0]["ticker"].replace("/", "-").replace(".", "-")
    return None


# 해외 법인이 미국에 낸 **한 종류뿐인 보통주**의 공시 표기. 네덜란드 법인의
# 뉴욕 등록주(ASML `N Y REGISTRY SHS`)도 여기 든다 — ADR 이 아니라 본주 그대로다.
# 종류 글자(CL A·SHS CL C)·우선주·단위(UNIT)는 넣지 않는다. 허벌라이프는
# `COM SHS` 로 적는다(바우포스트 2026-06-30).
PLAIN = re.compile(r"COM(?:MON)?(?: STOCK| SHS)?|SHS|ORD(?: SHS)?|ORDINARY SHARES|"
                   r"N ?Y REGISTRY SHS|NY REG(?:ISTRY)? SHS|REG SHS|NAMEN AKT")
# OpenFIGI 의 securityType. 뉴욕 등록주는 'NY Reg Shrs' 로 온다(2026-09-28 러너 실측 —
# 넓은 칸 securityType2 는 'Depositary Receipt' 라 그쪽으로는 가릴 수 없다). ADR 은 'ADR'.
SHARE_TYPES = {"Common Stock", "NY Reg Shrs"}
# 회사 이름이 아니라 **주식 종류**를 적은 낱말. OpenFIGI 는 뉴욕 등록주 이름 끝에
# 종류를 붙인다: 'ASML HOLDING NV-NY REG SHS'(실측). 공시는 'ASML HLDG NV'.
NOT_NAME = {"HLDG", "HLDNGS", "NY", "N", "Y", "REG", "REGISTRY", "SHS"}
# 13F 의 이름 칸도 28글자에서 잘린다(듀케인 `Seagate Technology Hldngs Pl` ·
# `Taiwan Semiconductor Manufac`, 2026-06-30). OpenFIGI 쪽과 같은 길이다.
CUT = 28


# 법인 소재지 꼬리. OpenFIGI 는 `NU HOLDINGS LTD/CAYMAN ISL-A` 처럼 이름 뒤에
# `/소재지` 를 붙이고 그 뒤에 종류 꼬리를 또 단다(ARK 2026-06-30 러너 실측).
# 공시는 `NU Holdings Ltd`. 끝의 종류 꼬리(`-A`)는 남기고 소재지만 뗀다.
DOMICILE = re.compile(r"\s*/[A-Za-z][A-Za-z .]*?/?(?=\s*-\s*[A-Za-z]\s*$|\s*$)")


def name_words(name):
    """비교용 낱말. `N.V.` 처럼 한 글자씩 끊긴 낱말은 붙여서(`NV`) 회사 형태로 버린다."""
    joined = re.sub(r"\b([A-Za-z])\.(?=[A-Za-z]\b)", r"\1", DOMICILE.sub("", str(name)))
    return [w for w in norm(joined) if w not in NOT_NAME]


def same_issuer(figi, filed):
    """공시는 `ASML HLDG NV`, OpenFIGI 는 `ASML HOLDING NV-NY REG SHS` 로 적는다.

    OpenFIGI 는 A주에 꼬리를 단다: `TORM PLC-A`, `XP INC - CLASS A`,
    `LIBERTY GLOBAL LTD-A`(2026-09-28 러너 실측). 공시는 `TORM PLC` 뿐이다.
    **A 만** 떼고 B·C 는 남긴다 — B·C 꼬리면 공시와 다른 종류일 수 있다.
    A 를 떼어 붙인 것도 종가를 받은 뒤 분기말 가격으로 다시 잰다(`mark_matches`).

    바우포스트에서 두 가지가 더 나왔다(2026-09-28 러너 실측).
    - 줄임말: 공시 `AXALTA COATING SYS LTD` · OpenFIGI `AXALTA COATING SYSTEMS LTD`.
      그래서 낱말끼리 한쪽이 다른 쪽의 앞부분(3글자 이상)이어도 같다고 본다.
    - 잘린 이름: OpenFIGI `NORWEGIAN CRUISE LINE HOLDIN` — 28글자에서 끊겼다.
      28글자 이상이면 끝 낱말은 잘렸을 수 있어 빼고, 남은 낱말이 공시 이름의
      앞부분과 맞는지 본다. 이렇게 붙인 것도 전부 종가 대조를 한 번 더 거친다."""
    a, b = name_words(figi), name_words(filed)
    if a[-1:] == ["A"] and b[-1:] != ["A"]:
        a = a[:-1]
    if sorted(a) == sorted(b):
        return True
    # 끝이 종류 꼬리(`-C`)면 잘린 이름이 아니다 — 28글자여도 그 글자를 떼면
    # C주가 A주 공시와 같은 회사로 붙는다(`LIBERTY GLOBAL LTD/BERMUDA-C` 는 딱 28글자).
    if len(str(figi).strip()) >= CUT and len(a) >= 3 and not re.search(r"-\s*[A-Za-z]\s*$", str(figi)):
        a = a[:-1]
        b = b[:len(a)]
    elif len(str(filed).strip()) >= CUT and len(b) >= 3:
        # 공시 쪽이 잘렸다 — 끝 낱말(`Pl`)은 반쪽일 수 있어 빼고 앞부분만 본다.
        b = b[:-1]
        a = a[:len(b)]
    same = lambda x, y: x == y or (min(len(x), len(y)) >= 3 and (x.startswith(y) or y.startswith(x)))
    return len(a) == len(b) >= 1 and all(same(x, y) for x, y in zip(a, b))


def parse_chart(payload, ticker, now):
    result = payload.get("chart", {}).get("result")
    if not result or payload["chart"].get("error"):
        raise ValueError(f"{ticker}: missing chart")
    row = result[0]
    meta = row["meta"]
    if not row.get("timestamp") and not meta.get("currency"):
        raise EmptyChart(f"{ticker}: price source returned no prices")
    if meta.get("currency") != "USD" or str(meta.get("symbol") or "").upper() != ticker.upper():
        # 무엇이 왔는지 남긴다 — 문구만 있으면 정찰을 따로 돌려 봐야 안다(2026-11-03 STKL).
        raise ValueError(f"{ticker}: symbol/currency mismatch "
                         f"(got symbol {meta.get('symbol')!r}, currency {meta.get('currency')!r})")
    traded = last_trade(payload)
    if traded and (now.astimezone(NY).date()-traded).days > 7:
        raise Halted(ticker, traded.isoformat())
    stamps = row.get("timestamp", [])
    closes = row["indicators"]["quote"][0]["close"]
    if len(stamps) != len(closes):
        raise ValueError(f"{ticker}: unequal timestamps/prices")
    # Current day's chart bar may still be an intraday last price. Wait until 20:00 ET.
    local = now.astimezone(NY)
    cutoff = local.date() if local.hour >= 20 else local.date()-dt.timedelta(days=1)
    values = {}
    for stamp, close in zip(stamps, closes):
        day = from_epoch(stamp).astimezone(NY).date()
        if day <= cutoff and isinstance(close, (int, float)) and not isinstance(close, bool) and math.isfinite(close) and close > 0:
            values[day.isoformat()] = round(close, 4)
    splits = {from_epoch(int(v["date"])).astimezone(NY).date().isoformat():
              f"{v['numerator']}:{v['denominator']}"
              for v in row.get("events", {}).get("splits", {}).values()}
    if not values:
        raise ValueError(f"{ticker}: no completed closing prices")
    return sorted(values.items()), splits


def merge_series(old, values, splits, start, full):
    """Never replace 15 years with a short response, or combine split bases."""
    if old and old.get("splits", {}) != splits and not full:
        raise ValueError("split basis changed: full refresh required")
    previous = dict(old.get("values", [])) if old else {}
    incoming = dict(values)
    if full and previous:
        if max(incoming) < max(previous):
            raise ValueError("full refresh would remove newer saved closing prices")
        expected = [day for day in previous if day >= start and day <= max(incoming)]
        if len([day for day in incoming if day >= start]) < len(expected)*.98:
            raise ValueError("full refresh is unexpectedly shorter than saved history")
    merged = incoming if full else previous | incoming
    return {"values": [[day, merged[day]] for day in sorted(merged) if day >= start], "splits": splits}


def collect(required, previous, now, full=False, known=None, since=None, quarter_marks=None):
    saved = previous.get("series", {})
    # Weekly/full verification also catches ticker changes of the same security.
    missing = [c for c in required if full or now.weekday() == 5 or not saved.get(c, {}).get("ticker")]
    # **팔린 종목은 방문자 파일에 안 쌓는다.** 이 파일은 방문자가 통째로 받는
    # 것인데 화면이 읽는 것은 지금 보유 종목뿐이다. 그대로 두면 버크셔 한
    # 명만으로 242종목 18MB, 여덟 명이면 73MB 가 된다(2026-09-23 실측).
    # 버리는 값은 재진입 때 한 번 다시 받는 것뿐이고(28년에 37번 · 요청 1번 ·
    # 74KB), 그 길은 새 종목이 처음 들어올 때와 같은 길이라 이미 돈다 —
    # 파일에 없으면 **그 종목이 공시에 처음 나온 분기까지** 다시 훑으므로
    # 안 들고 있던 사이의 분할·분사도 그 한 번에 같이 들어온다.
    # 받기에 실패한 종목은 보유 목록에 그대로 있으므로 옛 값이 남는다.
    series = {c: saved[c] for c in required if c in saved}
    errors = []
    unpriced = {}
    truncated = []
    unverified = set()
    try:
        outage = set()
        mapped = resolve(missing, required, known or {}, unverified, outage) if missing else {}
        answered = True
    except Exception as exc:
        mapped = {}
        errors.append(f"ticker mapping unavailable: {exc}")
        # OpenFIGI 가 **답을 못 한** 날의 '짝 없음'은 알려진 상태가 아니라 고장이다.
        answered = False
    start = years_before(now.astimezone(NY).date())-dt.timedelta(days=7)
    for cusip, identity in sorted(required.items()):
        old = saved.get(cusip, {})
        ticker = mapped.get(cusip) or old.get("ticker")
        try:
            if not ticker:
                raise (Unpriced if answered and cusip not in outage else ValueError)("exact CUSIP mapping unavailable")
            refresh = full or not old.get("values") or now.weekday() == 5
            # 상장 때부터는 **종목마다 한 번만** 훑는다. 1983년 분할은 앞으로도
            # 1983년 분할이라, 매주 40년치 바를 다시 받아 같은 답을 얻는 것은
            # 낭비다(주 1회 10.8MB → 33MB). 이미 훑어 둔 종목은 예전처럼 15년
            # 창만 받고, 창 밖 분할은 저장된 책에서 가져온다.
            # 15년 창보다 늦게 들어온 종목이라도 가격은 창을 채워야 한다.
            need = min((since or {}).get(cusip, start.isoformat()), start.isoformat())
            scanned = old.get("splitsFrom") if old.get("ticker") == ticker else None
            deep = not scanned or scanned > need
            first = ((dt.date.fromisoformat(need) if deep else start) if refresh
                     else dt.date.fromisoformat(old["values"][-1][0])-dt.timedelta(days=10))
            def download(day, verify=False):
                p1 = int(dt.datetime.combine(day, dt.time(), NY).timestamp())
                url = ("https://query1.finance.yahoo.com/v8/finance/chart/"+urllib.parse.quote(ticker, safe="")+
                       f"?period1={p1}&period2={int(now.timestamp())}&interval=1d&events=splits")
                try:
                    payload = request(url)
                except urllib.error.HTTPError as exc:
                    # 한 번도 받은 적 없는 티커를 시세 쪽이 모른다(상장 폐지 등).
                    # 받아 둔 종가가 있던 티커가 사라진 것은 고장으로 남긴다.
                    if exc.code == 404 and not old.get("values"):
                        raise Unpriced(f"price source does not know {ticker}") from exc
                    raise
                try:
                    parsed = parse_chart(payload, ticker, now)
                except EmptyChart as exc:
                    # 404 와 같은 규칙: 한 번도 받은 적 없는 티커면 알려진 상태,
                    # 받아 둔 종가가 있던 티커가 비면 고장으로 남긴다.
                    if not old.get("values"):
                        raise Unpriced(f"price source does not know {ticker}") from exc
                    raise
                except Halted as exc:
                    raise Unpriced(STOPPED+exc.since) from exc
                # 한 번 멈춘 것으로 적은 종목은 **다시 거래될 때까지** 멈춘 것이다. 평일에
                # 받는 열흘은 멀쩡해 보여서, 이 줄이 없으면 토요일에 멈췄다가 화요일에
                # 풀리고 목요일에 또 멈춰 같은 종목을 두 번 알린다(IRDM 2026-12-19~24).
                traded = last_trade(payload)
                before = previous.get("unpriced", {}).get(cusip, {}).get("reason")
                if traded and before == STOPPED+traded.isoformat():
                    raise Unpriced(before)
                first_trade = payload["chart"]["result"][0]["meta"].get("firstTradeDate")
                if verify and first_trade:
                    expected = max(day, from_epoch(first_trade).astimezone(NY).date())
                    # **숫자를 남긴다.** 2026-10-10 에 ET 가 여기서 걸렸는데 문구만 있어서
                    # 야후가 무엇을 보냈는지 정찰을 따로 돌려 봐야 했다 — 15년을 달라는
                    # 요청에 일봉 52개뿐이었다(월봉은 멀쩡했다). 바(bar)와 종가를 따로
                    # 세면 '바가 빠짐'과 '값이 비어 있음'도 갈린다.
                    got = parsed[0]
                    bars = len(payload["chart"]["result"][0].get("timestamp") or [])
                    seen = (f"first close {got[0][0]}, expected from {expected.isoformat()}, "
                            f"{bars:,} bars, {len(got):,} closes")
                    if dt.date.fromisoformat(got[0][0]) > expected+dt.timedelta(days=14):
                        raise Truncated(f"response starts too late for a full history ({seen})", traded)
                    elapsed = (dt.date.fromisoformat(got[-1][0])-expected).days
                    if len(got) < elapsed/365.25*252*.75:
                        raise Truncated(f"full history has unexpectedly few daily prices ({seen}, "
                                        f"want at least {int(elapsed/365.25*252*.75):,})", traded)
                return parsed
            values, splits = download(first, refresh)
            # Incremental responses only contain recent split events. Compare those;
            # a newly reported or changed event forces an entire history download.
            if not refresh:
                if any(old.get("splits", {}).get(day) != ratio for day, ratio in splits.items()):
                    refresh = True
                    values, splits = download(dt.date.fromisoformat(need) if deep else start, True)
                else:
                    splits = old.get("splits", {}) | splits
            def outside(events):
                # 이 응답에는 창 밖 분할이 없다. 지우지 말고 책에서 되살린다.
                return {d: v for d, v in old.get("splits", {}).items() if d < start.isoformat()} | events
            if refresh and not deep:
                splits = outside(splits)
            values, aligned = align_splits(values, splits)
            if not refresh and basis_shift(old.get("values"), values):
                refresh = True
                values, splits = download(dt.date.fromisoformat(need) if deep else start, True)
                if not deep:
                    splits = outside(splits)
                values, aligned = align_splits(values, splits)
            for note in aligned:
                print(f"{cusip} {ticker}: {note}", flush=True)
            if (now.astimezone(NY).date()-dt.date.fromisoformat(values[-1][0])).days > 7:
                raise ValueError("last closing price is more than seven days old")
            mark = (quarter_marks or {}).get(cusip, ("", 0))
            # 처음 붙일 때는 2% 로 잰다 — 이름으로 찾은 티커가 맞는 종목인지 가리는 자다.
            # 이미 그 티커로 종가를 받아 온 짝이면 정체는 그때 확인이 끝났고, 토요일에
            # 다시 재는 것은 자료가 망가지지 않았는지(분할 기준·엉뚱한 값) 보는 일이다.
            # 2026-11-14 TATT: 6월 공시는 나스닥 종가와 0.5% 차이였는데 9월 공시는 −3.4% —
            # 운용사가 다른 거래소(텔아비브) 값으로 매긴 것으로 보인다(짐작). 2% 로 계속 재면
            # 평일에는 안 재므로 **토요일마다** '처음 봄' 이 울린다. 망가진 자료는 그보다
            # 훨씬 크게 어긋난다(ENLV 병합 −93.75%) — 그래서 이미 받아 온 짝은 10% 로 잰다.
            settled = old.get("ticker") == ticker and bool(old.get("values"))
            if cusip in unverified and settled and not mark_matches(values, splits, mark):
                got = mark_close(values, splits, mark)
                if got and mark_matches(values, splits, mark, SETTLED):
                    print(f"{cusip} {ticker}: filing value differs from the close by "
                          f"{got[1]/mark[1]-1:+.2%} ({got[0]}) — already priced under this ticker, kept", flush=True)
            if cusip in unverified and not mark_matches(values, splits, mark, SETTLED if settled else .02):
                # 이름으로 붙인 티커가 다른 종류(A↔C)거나 다른 회사면 여기서 걸린다.
                # **얼마나 어긋났는지 숫자를 남긴다** — 오크트리의 토름(1위)이 여기
                # 걸렸는데 숫자가 없어 티커가 틀린 것인지 공시 기준가가 다른 것인지
                # (예: 코펜하겐 종가) 가릴 수 없었다(2026-09-28).
                got = mark_close(values, splits, mark)
                seen = (f"close {got[1]:.4f} on {got[0]} vs filing {mark[1]:.4f} for {mark[0]} "
                        f"({got[1]/mark[1]-1:+.2%})" if got else f"no close near {mark[0] or 'the filing date'}")
                raise Unpriced(f"{ticker} failed the quarter-end price check: {seen}")
            if refresh and deep:
                scanned = need
            series[cusip] = {**identity, "ticker": ticker, "currency": "USD",
                            **merge_series(old, values, splits, start.isoformat(), refresh),
                            **({"splitsFrom": scanned} if scanned else {})}
            print(f"{cusip} {ticker}: {len(series[cusip]['values'])} days, last {series[cusip]['values'][-1][0]}", flush=True)
        except Unpriced as exc:
            unpriced[cusip] = {"ticker": ticker or "", "reason": str(exc)}
        except Truncated as exc:
            truncated.append((cusip, ticker, exc))
        except Exception as exc:
            errors.append(f"{cusip} {ticker or '?'}: {exc}")
        time.sleep(.3)
    # 이력이 잘려 온 것이 고장인지 멈춘 종목인지는 **다른 종목을 다 받아 본 뒤에** 안다.
    # 시세 쪽이 적은 마지막 거래일이 시장의 마지막 거래일보다 앞이면, 장이 열렸는데도
    # 거래가 없었다는 뜻이라 멈춘 종목이다. 휴장일 달력이 필요 없는 자다 — 휴장이면
    # 다른 종목의 마지막 종가도 같이 앞에 있다. 7일을 기다리지 않아도 되므로 멈춘 종목마다
    # 첫 토요일에 '오류', 다음 주에 '처음 봄' 으로 두 번 울리던 것이 한 번이 된다.
    session = max((s["values"][-1][0] for s in series.values() if s.get("values")), default="")
    for cusip, ticker, exc in truncated:
        if exc.traded and exc.traded.isoformat() < session:
            unpriced[cusip] = {"ticker": ticker, "reason": STOPPED+exc.traded.isoformat()}
        else:
            errors.append(f"{cusip} {ticker}: {exc}")
    result = {"method": "split-adjusted-close", "series": series}
    if unpriced:
        result["unpriced"] = unpriced
    return result, errors


def write_if_changed(path, data):
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))+"\n"
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return True


def publish(cache, pairs, folder=None):
    """투자자마다 **그 사람의 최신 보유 종목만** 담은 파일을 쓴다.

    여덟 명이 한 파일을 같이 쓰면 버크셔 화면을 여는 사람도 여덟 명분을
    받는다. 창고에 아직 없는 종목(오늘 처음 들어온 것)은 빠지고, 화면은 그
    줄만 분기말 가격으로 그린다 — 지금과 같다."""
    folder = folder or PER
    series = cache.get("series", {})
    written = []
    for slug, book in pairs:
        own = {c: series[c] for c in sorted(required_cusips([book])) if c in series}
        if write_if_changed(folder / f"{slug}.json",
                            {"method": cache.get("method", "split-adjusted-close"), "series": own}):
            written.append(slug)
    return written


def stopped_notice(cusips, result, required, pairs, names):
    """거래가 멈춘 종목 안내문. 받는 사람은 비개발자라 무엇을 할지부터 적는다."""
    held = {slug: required_cusips([book]) for slug, book in pairs}
    out = ["고장이 아니고, 하실 일도 없습니다.", ""]
    for cusip in cusips:
        why, saved = result["unpriced"][cusip], result["series"].get(cusip, {}).get("values")
        owners = " · ".join(names[slug] for slug, h in held.items() if cusip in h)
        out += [f"{title(required[cusip]['name'])} ({why['ticker']}) — {owners} 보유",
                f"  마지막 거래 {why['reason'][len(STOPPED):]}. 그 뒤로 장이 열렸는데도 거래가 없습니다.",
                (f"  화면은 받아 둔 종가(마지막 {saved[-1][0]})까지 그대로 그립니다." if saved
                 else "  받아 둔 종가가 없어 화면은 분기말 가격으로만 그립니다."), ""]
    out += ["대개 인수됐거나 상장 폐지된 종목입니다.",
            "다음 분기 공시에서 빠지면 화면 목록에서도 저절로 빠집니다.",
            "다시 거래되지 않는 한 이 종목은 더 알리지 않습니다."]
    return "\n".join(out)+"\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--publish", action="store_true",
                        help="받지 않고 창고에서 투자자별 파일만 다시 만든다")
    args = parser.parse_args()
    investors = registry.load()
    # 방금 등록해 공시를 한 번도 안 받은 투자자는 건너뜁니다. 책도 투자자 파일도
    # 없으면 지킬 가격이 아직 없습니다. 둘 중 하나라도 있으면 strict 가 멈춥니다 —
    # 책만 사라진 것을 전량 매도로 읽어 가격을 지우면 안 되기 때문입니다.
    fresh = [i for i in investors
             if not i.output.exists() and not (PER / f"{i.slug}.json").exists()]
    for investor in fresh:
        print(f"{investor.slug}: 공시도 주가 파일도 아직 없습니다 — 이번에는 건너뛰고 창고에서 아무것도 안 지웁니다")
    investors = [i for i in investors if i not in fresh]
    catalog = books(investors, strict=True)
    required = required_cusips(catalog)
    # 모든 활성 투자자의 책이 있어야 매도 여부를 알 수 있습니다(strict=True).
    # 전체 보유 목록이 비어도 기존 가격 캐시를 보존합니다.
    if not required:
        raise SystemExit("no investor book holds anything: refusing to rewrite the price cache")
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    # strict=True 라 책은 투자자 순서대로 빠짐없이 온다.
    pairs = list(zip([i.slug for i in investors], catalog))
    if args.publish:
        print("다시 쓴 투자자 파일:", publish(previous, pairs) or "없음")
        return
    known = json.loads((ROOT / "data/titans/tickers.json").read_text(encoding="utf-8"))
    result, errors = collect(required, previous, dt.datetime.now(UTC), args.full, known,
                             first_seen(catalog), marks(catalog))
    if fresh:
        # 건너뛴 투자자가 있으면 창고에서 아무것도 지우지 않습니다. 정말 새 투자자면
        # 지울 것이 없고, 혹시 책과 투자자 파일을 둘 다 잃은 것이라면 그 가격을
        # 매도로 읽어 지우면 안 됩니다.
        kept = previous.get("series", {})
        result["series"] = {**{c: kept[c] for c in kept if c not in result["series"]},
                            **result["series"]}
    if (result["series"] != previous.get("series", {})
            or result.get("unpriced", {}) != previous.get("unpriced", {})):
        write_if_changed(OUT, result)
    # 받기에 실패한 종목이 있어도 받은 것은 투자자 파일까지 내보낸다.
    publish(result, pairs)
    # 짝이 없는 종목은 **처음 볼 때만** 빨간불로 알린다. 오크트리처럼 워런트·
    # 해외 두 종류 주식을 든 투자자는 이런 줄이 늘 몇 개 있어서, 매일 울리면
    # 진짜 고장(통신·형식)이 묻힌다(6-2). 고장은 지금처럼 매번 빨간불이다.
    seen = previous.get("unpriced", {})
    unpriced = result.get("unpriced", {})
    # 받아 둔 종가가 있는 종목(거래가 멈춘 ROKU 등)은 그 종가까지 그린다 — 화면이 하는
    # 일을 그대로 적는다. 없는 종목만 분기말 가격으로 그린다.
    def drawn(c):
        kept = result["series"].get(c, {}).get("values")
        return f"받아 둔 종가(마지막 {kept[-1][0]})까지 그립니다" if kept else "분기말 가격으로만 그립니다"
    # 거래가 멈춘 종목은 고장이 아니라 **소식**이다. 빨간불 없이 안내로 한 번만 보낸다
    # (2026-12-26 — 11-14 부터 온 주가 빨간불 9번에 전부 거래가 멈춘 네 종목이 있었고,
    # 8번은 그것뿐이었다).
    # 짝을 못 찾은 종목의 '처음 봄' 은 우리 규칙의 구멍일 수 있어 예전처럼 빨간불이다.
    stopped, news = [], []
    for cusip, why in sorted(unpriced.items()):
        label = f"{cusip} {why['ticker'] or '?'}"
        if cusip in seen:
            print(f"{label}: 알려진 상태 — {drawn(cusip)} ({why['reason']})")
        elif why["reason"].startswith(STOPPED):
            stopped.append(cusip)
            print(f"{label}: 거래가 멈춘 종목 — 처음 봄, {drawn(cusip)} ({why['reason']})")
        else:
            news.append(f"{label}: {why['reason']} — 처음 봄, 이 줄은 {drawn(cusip)}")
    # **시세 쪽이 통째로 낡은 날**까지 안내로 안심시키면 안 된다. 지금은 349종목 중
    # 4종목이 멈춰 있다(2026-12-25). 한꺼번에 많으면 그 상태가 풀릴 때까지 매번 빨간불이다.
    halted = sum(w["reason"].startswith(STOPPED) for w in unpriced.values())
    if halted > max(10, len(required)*.05):
        errors.append(f"{halted} of {len(required)} holdings show no recent trade: the price source itself may be stale")
        stopped = []
    STOPPED_ALERT.unlink(missing_ok=True)
    if stopped:
        names = {i.slug: i.name["ko"] for i in investors}
        STOPPED_ALERT.write_text(stopped_notice(stopped, result, required, pairs, names), encoding="utf-8")
    if errors or news:
        raise SystemExit("\n".join(errors + news))


if __name__ == "__main__":
    main()
