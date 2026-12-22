"""
거장들의 선택 — 등록된 투자자 한 명의 13F 공시를 JSON 으로 저장합니다.

`scripts/probe_sec.py` 가 정찰한 결과로 만든 것입니다. 세 번 돌려서
알아낸 것이 아래 셋이고, **셋 다 짐작했으면 틀렸을 자리**입니다.

  1. 보유 목록 파일 이름에 규칙이 없다
       2026-06-30  56757.xml
       2016-12-31  form13fInfoTable.xml
     이름을 박으면 한 분기는 되고 다음 분기에 깨진다. **목차(index.json)를
     읽어서 primary_doc.xml 이 아닌 XML 을 고른다.**
     제출 목록의 primaryDocument 를 따라가면 안 된다 — 그것은 사람 보라고
     만든 표지(xslForm13F_X02/...)이고 종목이 하나도 없다.

  2. 한 줄이 한 종목이 아니다
     같은 회사가 여러 관리 주체나 주식 종류 때문에 여러 줄로 나올 수 있다.
     공시의 tableEntryTotal(89)은 **줄 수**이지 종목 수가 아니다.
     cusip 으로 묶어서 더해야 실제 보유가 나온다.

  3. 금액 단위는 SEC 제출 규격을 따른다
     2023-01-03 EDGAR 22.4.1부터 천 달러 대신 달러로 제출한다.
     보고 분기가 아니라 각 원본·정정의 제출일로 판단한다. 저가주나
     고가주 포트폴리오는 금액÷주식수로 단위를 추측하면 1000배 틀린다.

투자자·CIK·저장 파일은 data/titans/investors.json 에서 고릅니다.
금액은 전부 달러로 맞춰 둡니다.

정정 공시(13F-HR/A)는 표지의 종류를 읽어 수치에 반영합니다 —
이유는 list_filings() 안에 적어 뒀습니다.

저장 위치: scripts/fetch_13f.py
"""

import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from titans.registry import one
from titans.sec import form_rows, get

OUT = "data/titans/berkshire.json"
# 정정 공시가 새로 뜨면 이 파일을 남깁니다. 워크플로가 이것을 보고 텔레그램을
# 보냅니다. **저장소에 커밋하지 않습니다** — 알림용 쪽지일 뿐입니다.
ALERT = "amend-alert.txt"

# 직접 실행과 기존 단위 검사의 기본값입니다. 자동 실행은 registry의 값을 넘깁니다.
CIK = "0001067983"
MANAGER_NAME = "Berkshire Hathaway Inc"
# 예전 법인 번호(공시를 멈춘 것)와, 접수번호마다 누가 냈는지. SEC 원문 폴더는
# 낸 법인의 CIK 아래에 있으므로 받을 때 이 표를 봅니다(테퍼 — CLAUDE.md 9-3).
PREDECESSORS: list[str] = []
# 예전 번호 중 겹치는 분기를 **합칠** 번호(애크먼). 나머지는 겹치면 지금 번호가 이깁니다.
MERGE: set[str] = set()
ACC_CIK: dict[str, str] = {}
FORM = "13F-HR"
# 대신 13F 를 내는 운용사(registry 의 Reporter) — 오크트리는 2026년 3분기부터 브룩필드.
REPORTERS: list = []
# 우리 번호가 낸 13F-NT("내 보유는 다른 운용사가 신고한다") — list_filings 가 채웁니다.
NOTICE_FORMS = ("13F-NT", "13F-NT/A")
NOTICES: list[dict] = []
# 대신 낼 곳이 정해지지 않은 13F-NT 가 새로 뜨면 남기는 쪽지(텔레그램용, 커밋하지 않음).
# 오크트리가 13F-NT 로 바뀐 것을 한 달 동안 몰랐던 자리입니다(2026-12-19).
NOTICE_ALERT = "notice-alert.txt"
MAX_BYTES = 64 * 1024 * 1024


def local(tag: str) -> str:
    """`{네임스페이스}infoTable` → `infoTable`."""
    return tag.split("}")[-1]


def num(s: str | None) -> int:
    """숫자만 남겨서 정수로. 빈 값은 0."""
    if not s:
        return 0
    d = re.sub(r"[^\d]", "", s)
    return int(d) if d else 0


def rows_of(xml: bytes) -> list[dict]:
    """정보표에서 줄을 그대로 꺼냅니다. 묶지도 고치지도 않습니다."""
    out = []
    root = ET.fromstring(xml)
    for el in root.iter():
        if local(el.tag) != "infoTable":
            continue
        f = {}
        for kid in el.iter():
            k = local(kid.tag)
            if kid.text and kid.text.strip():
                f.setdefault(k, kid.text.strip())
        out.append({
            "name": f.get("nameOfIssuer", ""),
            "class": f.get("titleOfClass", ""),
            "cusip": (f.get("cusip", "") or "").upper(),
            "value": num(f.get("value")),
            "shares": num(f.get("sshPrnamt")),
            "type": f.get("sshPrnamtType", ""),     # SH(주식) / PRN(원금)
            "putCall": f.get("putCall", ""),        # 없는 분기가 대부분
            # 함께 실린 운용사 순번("7", "1,2") — 다른 곳이 대신 낸 공시에서
            # 투자자 몫만 고를 때 씁니다(`kept_rows`). 묶을 때(fold)는 버립니다.
            "manager": f.get("otherManager", ""),
        })
    return out


def date_scale(filed: str) -> int:
    """SEC EDGAR 22.4.1 (2023-01-03): thousands → dollars by filing date.

    SEC: https://content.govdelivery.com/accounts/USSEC/bulletins/3401c41
    An amendment to an older quarter follows its own submission date."""
    return 1000 if date.fromisoformat(filed) < date(2023, 1, 3) else 1


UNIT_OF = {"thousands": 1000, "usd": 1}     # 저장된 표식 → 배수 (없으면 모름)


def anchor_prices(holdings) -> dict:
    """저장된 분기의 **분기말 가격**(달러 금액 ÷ 주식수) — 다음 공시의 단위를 가릴 자."""
    return {h["cusip"]: h["value"] / h["shares"] for h in holdings or []
            if not h.get("putCall") and (h.get("type") or "SH") == "SH"
            and h.get("shares", 0) > 0 and h.get("value", 0) > 0}


def unit_by(rows: list[dict], filed: str, anchor=None, habit=None) -> tuple[int, str]:
    """금액 단위(1 = 달러, 1000 = 천 달러)와 그렇게 정한 근거.

    기본은 제출일 규칙입니다. 그런데 **2023년 이후에도 천 달러로 내는 곳이
    있습니다**(정찰 2·3차: 드러켄밀러·클라만, 금액÷주식수 $0.09·$0.13).
    **주가 수준만으로 정하면 안 됩니다** — 값싼 주식만 든 투자자를 틀리게
    잡습니다(아래 검사). 그래서 **같은 종목의 직전 분기 가격**과 견줍니다.
    한 분기 사이에 주가가 1000배 움직이는 일은 없으므로, 날짜 규칙으로 읽은
    값이 100배 넘게 어긋나고 다른 단위로 읽은 값이 10배 안에 들어올 때만
    뒤집습니다. 겹치는 종목이 셋이 안 되면 같은 시대(2023년 전/후)의 직전
    분기 단위(`habit`)를 따르고, 그것도 없으면 날짜 규칙입니다."""
    by_date = date_scale(filed)
    if anchor:
        pairs = [(r["value"] / r["shares"], anchor[r["cusip"]]) for r in rows
                 if not r.get("putCall") and (r.get("type") or "SH") == "SH"
                 and r.get("shares", 0) > 0 and r.get("value", 0) > 0
                 and anchor.get(r["cusip"], 0) > 0]
        if len(pairs) >= 3:
            off = {s: abs(median(math.log10(raw * s / a) for raw, a in pairs)) for s in (1, 1000)}
            other = 1 if by_date == 1000 else 1000
            if off[by_date] > 2 and off[other] < 1:
                return other, "prev-quarter"
            return by_date, "date"
    if habit in (1, 1000):
        return habit, ("date" if habit == by_date else "habit")
    return by_date, "date"


def unit_scale(rows: list[dict], filed: str, anchor=None, habit=None) -> tuple[int, float]:
    """단위와 금액÷주식수 중앙값(로그용). unknown dates must not guess a unit."""
    r = [x["value"] / x["shares"] for x in rows
         if x["type"] == "SH" and x["shares"] > 0 and x["value"] > 0]
    return unit_by(rows, filed, anchor, habit)[0], (median(r) if r else 0.0)


def fold(rows: list[dict], scale: int) -> list[dict]:
    """같은 종목을 묶어서 더합니다.

    **줄 수가 곧 종목 수가 아닙니다** — 자회사 조합마다 한 줄이라
    같은 회사가 여러 번 나옵니다. 주식과 원금(PRN), 콜과 풋은 서로 다른
    것이므로 묶는 열쇠에 함께 넣습니다."""
    agg: dict[tuple, dict] = {}
    for x in rows:
        key = (x["cusip"], x["class"], x["type"], x["putCall"])
        a = agg.get(key)
        if a is None:
            a = agg[key] = {"cusip": x["cusip"], "name": x["name"],
                            "class": x["class"], "value": 0, "shares": 0,
                            "lines": 0}
            if x["type"] != "SH":
                a["type"] = x["type"]
            if x["putCall"]:
                a["putCall"] = x["putCall"]
        a["value"] += x["value"] * scale
        a["shares"] += x["shares"]
        a["lines"] += 1
    out = sorted(agg.values(), key=lambda a: -a["value"])
    return out


def combine(parts: list[list[dict]]) -> tuple[list[dict], list[dict]]:
    """두 법인이 **같은 분기**에 낸 보유를 합칩니다(애크먼 — 지주회사와 펀드).

    서로 다른 주머니이므로 같은 종목은 **더합니다**. 정찰 6차에서 하워드 휴즈가
    펀드 18,852,064주 + 지주회사 9,000,000주 = 합쳐 낸 다음 분기 27,852,064주로
    한 주도 안 틀리고 맞았습니다.

    **같은 주식을 두 법인이 다 신고한 줄은 한 번만 셉니다** — 주식 수가 같고 금액이
    1% 안이면 중복으로 봅니다(사용자 판단: "중복은 제외"). 뺀 줄은 돌려줘서
    자료에 남깁니다."""
    out: dict[tuple, dict] = {}
    dups: list[dict] = []
    for part in parts:
        for h in part:
            key = (h["cusip"], h["class"], h.get("type", "SH"), h.get("putCall", ""))
            a = out.get(key)
            if a is None:
                out[key] = dict(h)
            elif (a["shares"] == h["shares"]
                  and abs(a["value"] - h["value"]) <= 0.01 * max(a["value"], h["value"], 1)):
                dups.append(dict(h))
            else:
                a["value"] += h["value"]
                a["shares"] += h["shares"]
                a["lines"] += h["lines"]
    return sorted(out.values(), key=lambda a: -a["value"]), dups


def submission_blocks(cik: str, contact: str, filed_after: str | None = None):
    """한 번호의 제출 목록 전부 — 최근 목록 + 쪼개진 옛 목록. 하나라도 못 받으면 None.

    최근 목록(filings.recent)만 보면 2016년까지밖에 안 올라갑니다(실측:
    39건). 더 옛것은 filings.files 에 별도 파일로 쪼개져 있습니다.
    `filed_after` 를 주면 그날 전에 끝난 옛 조각(filingTo)은 받지 않습니다 —
    대신 내는 운용사(브룩필드)는 제출이 많고, 시작 분기 전의 목록은 볼 것이 없습니다.
    filingTo 가 없는 조각은 예전처럼 받습니다."""
    body = get(f"https://data.sec.gov/submissions/CIK{cik}.json", contact)
    if not body:
        return None
    fil = json.loads(body).get("filings") or {}
    blocks = [fil.get("recent") or {}]
    for f in (fil.get("files") or []):
        nm = f.get("name")
        if not nm:
            continue
        if filed_after and f.get("filingTo") and str(f["filingTo"]) < filed_after:
            # 대신 내는 운용사의 옛 목록 조각 — 시작 분기 전에 낸 것뿐이라 볼 것이 없습니다.
            continue
        b = get(f"https://data.sec.gov/submissions/{nm}", contact)
        if not b:
            # 반쪽 목록으로 저장하면 옛 분기와 정정 표시가 사라집니다.
            # 다음 실행에서 다시 받도록 전체 목록을 실패로 돌립니다.
            return None
        blocks.append(json.loads(b))
    return blocks


def reporter_of(item: dict):
    """대신 낸 공시(또는 그렇게 받은 분기)면 그 운용사 설정, 아니면 None."""
    cik = item.get("via")
    if isinstance(cik, dict):          # 저장된 분기의 via 묶음
        cik = cik.get("cik")
    found = None
    for rep in REPORTERS:
        if cik and rep.cik == cik and rep.start <= str(item.get("period") or ""):
            found = rep
    return found


def list_filings(contact: str) -> tuple[list[dict], list[dict]]:
    """13F-HR 을 전부 모읍니다 — 최근 목록 + 쪼개진 옛 목록까지."""
    global NOTICES  # noqa: PLW0603
    NOTICES = []
    out, amend = [], []
    # 겹친 분기에서 합칠 예전 번호의 원본 — 분기별로 모았다가 끝에 짝을 붙입니다.
    overlap: dict[str, list[dict]] = {}
    # 지금 번호가 먼저입니다 — 예전 번호의 공시는 지금 번호의 첫 분기보다
    # 앞선 것만 받습니다(겹치는 분기는 지금 법인의 것이 이깁니다).
    # 예외: MERGE 에 든 번호는 겹친 분기도 받아 **지금 번호의 같은 분기와 합칩니다.**
    for cik in [CIK, *PREDECESSORS]:
        blocks = submission_blocks(cik, contact)
        if blocks is None:
            return [], []

        first = min((x["period"] for x in out if x.get("period")), default=None)
        for block in blocks:
            if cik == CIK:
                NOTICES.extend(form_rows(block, NOTICE_FORMS))
            for item in form_rows(block):
                form = item.pop("form")
                late = bool(cik != CIK and first and item.get("period")
                            and item["period"] >= first)
                if late and cik not in MERGE:
                    continue
                if cik != CIK:
                    item["cik"] = cik
                if item.get("accession"):
                    ACC_CIK[item["accession"]] = cik
                if late and form == FORM:
                    overlap.setdefault(item["period"], []).append(item)
                    continue
                (out if form == FORM else amend).append(item)

    # 겹친 분기: 지금 번호에 같은 분기가 있으면 그 공시의 짝(partners)으로 붙이고,
    # 없으면 예전 번호의 것을 그대로 씁니다.
    mine = {x["period"]: x for x in out if not x.get("cik")}
    for period, items in overlap.items():
        if period in mine:
            mine[period].setdefault("partners", []).extend(items)
        else:
            out.extend(items)

    # 대신 내는 운용사(오크트리 → 브룩필드): 우리 번호들이 13F-HR 을 안 낸 분기만
    # 그 운용사의 13F 와 정정을 가져옵니다. 우리 몫을 고르는 일은 main 이 합니다.
    # 우리 번호가 다시 직접 내면 그 분기는 직접 낸 것이 이깁니다.
    ours = {x["period"] for x in out}
    for i, rep in enumerate(REPORTERS):
        end = REPORTERS[i + 1].start if i + 1 < len(REPORTERS) else None
        blocks = submission_blocks(rep.cik, contact, filed_after=rep.start)
        if blocks is None:
            return [], []
        for block in blocks:
            for item in form_rows(block):
                form = item.pop("form")
                period = item.get("period") or ""
                if period < rep.start or (end and period >= end) or period in ours:
                    continue
                item["cik"] = item["via"] = rep.cik
                if item.get("accession"):
                    ACC_CIK[item["accession"]] = rep.cik
                (out if form == FORM else amend).append(item)

    # 정정 공시(13F-HR/A)는 여기서 **목록만** 모읍니다. 원문을 받아 수치에
    # 반영하는 일은 `apply_amendments` 가 뒤에서 합니다 — 정정이 달린 분기만
    # 골라서 받으므로 여기서 미리 받을 이유가 없습니다.
    amend = [x for x in amend if x["accession"] and x["period"]]
    out = [x for x in out if x["accession"] and x["period"]]
    out.sort(key=lambda x: x["period"])
    amend.sort(key=lambda x: x["period"])
    return out, amend


# 목차를 못 받은 것과, 목차는 받았는데 XML 이 아예 없는 것은 **다른 일**입니다.
NO_XML = "no-xml"


def filing_docs(acc: str, contact: str):
    """제출 폴더에서 **보유 목록 XML** 과 **표지** 를 함께 받습니다.

    이름을 짐작하지 않습니다. 목차가 주는 목록에서 primary_doc.xml 이 아닌
    .xml 중 가장 큰 것을 고릅니다 — 실측으로 이름이 분기마다 달랐습니다
    (56757.xml / form13fInfoTable.xml).

    XML 이 하나도 없으면 NO_XML 을 돌려줍니다. **고장이 아니라 옛 형식**입니다 —
    EDGAR 가 13F 에 XML 을 요구하기 전(2013년 중반 이전)에는 텍스트 문서였고,
    실측으로 1998-12-31 ~ 2013-03-31 의 58건이 전부 여기 해당합니다.
    이것을 '실패'로 세면 매주 58건이 찍혀서 **진짜 실패가 그 속에 묻힙니다.**"""
    a = re.sub(r"\D", "", acc)
    base = f"https://www.sec.gov/Archives/edgar/data/{int(ACC_CIK.get(acc, CIK))}/{a}"
    body = get(f"{base}/index.json", contact)
    if not body:
        return None, None
    items = ((json.loads(body).get("directory") or {}).get("item") or [])
    best, cover, oversized = None, None, False
    for it in items:
        nm = (it.get("name") or "")
        low = nm.lower()
        if not low.endswith(".xml"):
            continue
        try:
            size = int(it.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if low == "primary_doc.xml":
            cover = nm
            continue
        if size > MAX_BYTES:
            oversized = True
            continue
        if best is None or size > best[1]:
            best = (nm, size)
    if not best:
        # 새 XML이 너무 큰 것은 옛 텍스트 형식과 다릅니다. 실패로 남겨야
        # 텔레그램이 울리고 한도가 부족하다는 사실을 알 수 있습니다.
        return (None, None) if oversized else (NO_XML, None)
    return get(f"{base}/{best[0]}", contact), (get(f"{base}/{cover}", contact)
                                               if cover else None)


def cover_totals(xml: bytes | None) -> tuple[int | None, int | None]:
    """표지가 스스로 밝힌 총액과 줄 수. 우리 계산을 맞춰 볼 잣대입니다."""
    if not xml:
        return None, None
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None, None
    tot = ent = None
    for el in root.iter():
        t = local(el.tag)
        if t == "tableValueTotal":
            tot = num(el.text)
        elif t == "tableEntryTotal":
            ent = num(el.text)
    return tot, ent


# ── 다른 운용사가 대신 낸 공시에서 투자자 몫만 고르기 ──────────────────
#
# 오크트리는 2026년 3분기부터 13F 를 직접 내지 않고 13F-NT("내 보유는 다른
# 운용사가 신고한다")를 냈습니다. 그 몫은 모회사 브룩필드의 13F 에 실립니다.
# 브룩필드 공시는 여러 운용사를 합친 COMBINATION REPORT 이고, 표의 줄마다
# `otherManager` 칸에 **함께 실린 운용사의 순번**이 붙습니다. 순번이 누구인지는
# 표지의 `otherManagers2Info/otherManager2` 가 적습니다(정찰 2026-12-19).
#
#   표지   otherManager2 · sequenceNumber 7 · form13FFileNumber 028-05050 · Oaktree Capital Management
#   표     <otherManager>7</otherManager>
#
# **순번은 공시마다 바뀔 수 있으므로 파일번호(028-…)로 찾습니다.** 같은 표지의
# `otherManagersInfo` 는 반대 방향("이 운용사 몫을 대신 신고한 곳")이라 섞지 않습니다.

def file_key(value) -> tuple:
    """13F 파일번호를 비교할 열쇠 — '028-05050' 과 '28-5050' 을 같게 봅니다."""
    return tuple(int(x) for x in re.findall(r"\d+", str(value or "")))


def seq_tags(value) -> set[str]:
    """표의 `otherManager` 칸("7", "1,2", "01") → 순번 집합 {"7"} / {"1", "2"}."""
    return {str(int(x)) for x in re.findall(r"\d+", str(value or ""))}


def _manager_fields(el) -> dict:
    out = {}
    for kid in el.iter():
        if kid is el or len(kid):
            continue
        text = (kid.text or "").strip()
        tag = local(kid.tag)
        if not text:
            continue
        if tag == "form13FFileNumber":
            out["file_number"] = text
        elif tag in ("name", "cik", "sequenceNumber"):
            out.setdefault(tag, text)
    return out


def _cover_root(cover):
    if not cover:
        return None
    try:
        return ET.fromstring(cover)
    except ET.ParseError:
        return None


def included_managers(cover: bytes | None) -> dict[str, dict]:
    """표지의 '함께 실린 운용사' — 순번 → {file_number, name[, cik]}."""
    root = _cover_root(cover)
    out: dict[str, dict] = {}
    if root is None:
        return out
    for el in root.iter():
        if local(el.tag) != "otherManager2":
            continue
        info = _manager_fields(el)
        seq = seq_tags(info.pop("sequenceNumber", ""))
        if len(seq) == 1:
            out[seq.pop()] = info
    return out


def reporting_managers(cover: bytes | None) -> list[dict]:
    """표지의 '이 운용사 몫을 대신 신고한 곳'(otherManagersInfo) — 13F-NT 가 적는 목록."""
    root = _cover_root(cover)
    out = []
    if root is None:
        return out
    for el in root.iter():
        if local(el.tag) != "otherManagersInfo":
            continue
        for kid in el:
            if local(kid.tag) == "otherManager":
                info = _manager_fields(kid)
                if info:
                    out.append(info)
    return out


def own_file_number(cover: bytes | None) -> str:
    """표지가 밝힌 이 공시를 낸 운용사 자신의 13F 파일번호(coverPage 바로 아래)."""
    root = _cover_root(cover)
    if root is None:
        return ""
    for el in root.iter():
        if local(el.tag) != "coverPage":
            continue
        for kid in el:
            if local(kid.tag) == "form13FFileNumber" and (kid.text or "").strip():
                return kid.text.strip()
    return ""


def kept_rows(rows: list[dict], cover: bytes | None, file_numbers) -> tuple[list[dict], list[str]]:
    """다른 운용사가 낸 표에서 **우리 투자자의 파일번호가 붙은 줄만** 남깁니다.

    한 줄에 순번이 여럿이면("1,2") 그중 하나만 맞아도 우리 몫입니다 — 오크트리가
    직접 내던 시절에도 모든 줄이 모회사와 함께 적혀 있었습니다("1,2", 2026-06-30).
    돌려주는 것은 (남긴 줄, 맞은 순번)이고, 순번을 못 찾으면 빈 목록입니다."""
    want = {file_key(x) for x in file_numbers}
    seqs = sorted((s for s, info in included_managers(cover).items()
                   if file_key(info.get("file_number")) in want), key=int)
    if not seqs:
        return [], []
    keep = set(seqs)
    return [r for r in rows if seq_tags(r.get("manager")) & keep], seqs


# ── 정정 공시(13F-HR/A) 병합 ────────────────────────────────────────
#
# 정정에는 두 모양이 있고 처리가 **정반대**입니다.
#
#     RESTATEMENT    분기 전체를 다시 적어 보냄 → 원본을 버리고 갈아끼움
#     NEW HOLDINGS   비공개였던 몫만 뒤늦게 보냄 → 원본에 더함
#
# 예전에는 이것을 짐작할 수 없어서 일부러 안 합쳤습니다. **지금은 짐작하지
# 않습니다 — 공시 표지가 스스로 어느 쪽인지 적어 둡니다.** 2026-09-20 에
# XML 시대 8건의 원문을 전부 받아 확인했습니다(`probe_amendments.py`).
# 신호 셋이 서로 일치했습니다 — `amendmentType` 이 위 둘 중 하나를 명시하고,
# `confDeniedExpired` 와 `reasonForNonConfidentiality`(비공개 기간 만료)가
# NEW HOLDINGS 에만 붙습니다. 줄 수도 맞아떨어집니다(전체 재작성은 원본과
# 같은 152줄, 추가분은 1~4줄).
#
# **모르는 값을 만나면 합치지 않고 그 분기를 그대로 둡니다.** 조용히 넘어가는
# 것이 이 저장소에서 제일 위험합니다(`CLAUDE.md` 0번).
AMEND_RESTATE = "RESTATEMENT"
AMEND_NEW = "NEW HOLDINGS"


def amend_info(cover: bytes | None) -> dict:
    """정정 표지에서 **종류와 차례**를 읽습니다."""
    out = {"type": None, "no": None}
    if not cover:
        return out
    try:
        root = ET.fromstring(cover)
    except ET.ParseError:
        return out
    for el in root.iter():
        t = local(el.tag)
        if t == "amendmentType" and el.text:
            out["type"] = el.text.strip().upper()
        elif t == "amendmentNo" and el.text:
            out["no"] = num(el.text)
    return out


def one_doc(acc: str, contact: str, filed=None, anchor=None, habit=None, managers=None):
    """한 건을 받아 줄을 **달러로 환산해서** 돌려줍니다.

    분기마다 금액 단위가 다를 수 있으므로(천 달러/달러) 합치기 전에 먼저
    달러로 맞춥니다. 섞어 놓고 나중에 한 번에 곱하면 한쪽이 1000배 틀립니다.

    `managers` 가 있으면 다른 운용사가 대신 낸 공시입니다. 표 전체를 표지와
    맞춰 본 뒤 **우리 파일번호가 붙은 줄만** 남깁니다. 순번은 공시마다 그 공시
    표지에서 다시 찾습니다. 그때 돌려주는 총액·줄 수는 남긴 줄의 것입니다."""
    xml, cover = filing_docs(acc, contact)
    if xml is NO_XML:
        return None, "pre-xml"
    if not xml:
        return None, "받지 못함"
    try:
        rows = rows_of(xml)
    except ET.ParseError:
        return None, "XML 을 읽지 못함"
    if not rows:
        return None, "줄이 없음"
    try:
        scale, _ = unit_scale(rows, filed, anchor, habit)
    except (TypeError, ValueError):
        return None, "제출일을 몰라 금액 단위를 정하지 못함"
    for r in rows:
        r["value"] *= scale
    ctot, cent = cover_totals(cover)
    total, lines = (ctot * scale if ctot else None), cent
    if managers is not None:
        if not included_managers(cover):
            return None, "표지에 함께 실린 운용사 목록이 없어 우리 몫을 가릴 수 없음"
        full = sum(r["value"] for r in rows)
        if (total and abs(full - total) / total > 0.005) or (lines and lines != len(rows)):
            print(f"    {acc} 표 전체가 표지와 다릅니다 — 표 ${full/1e9:,.3f}B·{len(rows)}줄, "
                  f"표지 ${(total or 0)/1e9:,.3f}B·{lines}줄")
        rows, _ = kept_rows(rows, cover, managers)
        total, lines = sum(r["value"] for r in rows), len(rows)
    return {"acc": acc, "rows": rows, "scale": scale, "filed": filed,
            "total": total, "lines": lines, "amend": amend_info(cover)}, None


def merge_amendments(base: dict, accs: list[str], contact: str, filing_dates=None, anchor=None,
                     managers=None):
    """원본에 정정을 차례대로 적용합니다. `(결과, 잘못된 이유)` 를 돌려줍니다.

    **차례는 `amended_by` 배열 순서가 아니라 `amendmentNo` 입니다.**
    2026-09-20 실측으로 2023-09-30 은 배열에 2번이 먼저, 1번이 나중에
    들어 있었습니다. 배열 순서대로 적용하면 뒤늦게 공개된 한 줄을 더한 뒤
    전체 재작성이 그것을 통째로 덮어써서 **조용히 사라집니다.**"""
    plans = []
    for acc in accs:
        filed = (filing_dates or {}).get(acc)
        # 정정도 원본과 같은 투자자가 낸 것이라 같은 시대면 원본의 단위를 따릅니다
        # (추가분은 새 종목뿐이라 직전 가격과 겹치지 않을 수 있습니다).
        try:
            habit = base["scale"] if filed and date_scale(filed) == date_scale(base["filed"]) else None
        except (TypeError, ValueError):
            habit = None
        doc, why = one_doc(acc, contact, filed, anchor, habit, managers)
        if not doc:
            return None, f"{acc} {why}"
        kind = doc["amend"]["type"]
        if kind not in (AMEND_RESTATE, AMEND_NEW):
            return None, f"{acc} 정정 종류를 모릅니다 ({kind or '표지에 없음'})"
        if managers is not None and kind == AMEND_RESTATE and not doc["rows"]:
            # 대신 낸 곳이 전체를 다시 적었는데 우리 몫이 하나도 없으면 분기를 통째로
            # 지우는 셈입니다. 그럴 리 없으니 합치지 않고 사람이 보게 합니다.
            return None, f"{acc} 전체를 다시 적은 정정인데 우리 몫 줄이 없습니다"
        plans.append(doc)
    plans.sort(key=lambda d: (d["amend"]["no"] is None, d["amend"]["no"] or 0,
                              d["acc"]))

    rows = list(base["rows"])
    want_total, want_lines = base["total"], base["lines"]
    applied = []
    for d in plans:
        if d["amend"]["type"] == AMEND_RESTATE:
            rows = list(d["rows"])
            want_total, want_lines = d["total"], d["lines"]
        else:
            rows = rows + list(d["rows"])
            want_total = (want_total + d["total"]
                          if want_total is not None and d["total"] is not None
                          else None)
            want_lines = (want_lines + d["lines"]
                          if want_lines is not None and d["lines"] is not None
                          else None)
        applied.append({"accession": d["acc"], "type": d["amend"]["type"],
                        "no": d["amend"]["no"], "lines": len(d["rows"])})
    return {"rows": rows, "applied": applied,
            "want_total": want_total, "want_lines": want_lines}, None


def apply_amendments(quarters: list[dict], contact: str, filing_dates=None) -> tuple[int, list[str]]:
    """정정이 달린 분기의 수치를 다시 셉니다.

    **이미 반영한 분기는 다시 받지 않습니다**(`amended_applied` 와 대조).
    매주 도는 작업이라, 안 그러면 같은 원문을 영원히 다시 받습니다.

    돌려주는 것은 (반영한 분기 수, **합치지 못한 분기 목록**)입니다.
    합치지 못한 분기는 원본 숫자로 남으므로 **조용히 넘어가면 안 됩니다** —
    예전에는 여기서 `continue` 만 하고 종료코드가 0 이라, 워크플로가 초록불인데
    그 분기만 틀린 채로 있었습니다. `amend_gap`(2013년 이전 텍스트)은 영영 못
    합치는 **알려진 상태**라 여기 안 넣습니다 — 넣으면 매주 43건이 실패로 울려
    진짜 실패가 묻힙니다(CLAUDE.md 6-2)."""
    done = 0
    unmerged: list[str] = []
    for q in quarters:
        accs = q.get("amended_by") or []
        # `amend_gap` 이 적힌 분기는 **영영 못 합치는 것**이라 다시 안 받습니다.
        if not accs or q.get("amend_gap"):
            continue
        if {a.get("accession") for a in (q.get("amended_applied") or [])} == set(accs):
            continue

        # 원본은 저장해 둔 자기 자신의 가격과 단위가 자입니다.
        anchor = anchor_prices(q.get("holdings"))
        if q.get("partners"):
            # 두 법인의 공시를 합친 분기(애크먼). 정정은 **낸 법인의 원본에만**
            # 적용합니다 — 한쪽의 전체 재작성이 다른 쪽 몫까지 지우면 안 됩니다.
            bad = merge_partner_amendments(q, accs, contact, filing_dates, anchor)
            if bad:
                print(f"    {q['period']} 정정 병합 보류 — {bad}")
                unmerged.append(f"{q['period']} ({bad})")
            else:
                done += 1
            continue
        # 다른 운용사가 대신 낸 분기(오크트리 → 브룩필드)는 그 운용사의 정정입니다.
        # 원본과 정정 모두 **각자의 표지**에서 우리 순번을 다시 찾아 그 줄만 씁니다.
        managers = None
        if q.get("via"):
            rep = reporter_of({"via": q["via"], "period": q["period"]})
            if not rep:
                print(f"    {q['period']} 정정 병합 보류 — 대신 낸 운용사 설정이 등록부에 없습니다")
                unmerged.append(f"{q['period']} (대신 낸 운용사 설정이 없음)")
                continue
            managers = rep.managers
        base, why = one_doc(q["accession"], contact, q.get("filed"), anchor,
                            UNIT_OF.get(q.get("unit")), managers)
        if base and managers is not None and not base["rows"]:
            base, why = None, "우리 몫 줄이 없음"
        if not base:
            if why == "pre-xml":
                # 2013년 중반 이전은 텍스트 공시입니다. 사용자가 **투자자별
                # 일회성 변환**으로 확정한 영역이라 여기서 자동으로 합치지
                # 않습니다(`CLAUDE.md` 9-3-1). 한 번 적어 두고 다시 받지
                # 않습니다 — 매주 수십 건을 헛되이 받지 않게.
                q["amend_gap"] = "pre-xml"
                continue
            print(f"    {q['period']} 정정 병합 보류 — 원본을 {why}")
            unmerged.append(f"{q['period']} (원본을 {why})")
            continue

        merged, bad = merge_amendments(base, accs, contact, filing_dates, anchor, managers)
        if bad:
            # 합치지 않고 **원본 숫자를 그대로 둡니다.** 반쯤 합친 분기를
            # 남기는 것보다 안 합친 것이 낫습니다.
            print(f"    {q['period']} 정정 병합 보류 — {bad}")
            unmerged.append(f"{q['period']} ({bad})")
            continue

        rows = merged["rows"]
        held = fold(rows, 1)          # 이미 달러로 맞춰 둔 줄입니다
        q["lines"] = len(rows)
        q["total"] = sum(h["value"] for h in held)
        q["holdings"] = held
        q["amended_applied"] = merged["applied"]
        q.pop("amend_gap", None)

        # 합친 결과를 **공시가 스스로 밝힌 총액·줄 수**와 맞춰 봅니다.
        # 원본을 받을 때 하는 검산과 같은 것입니다.
        for key in ("total_mismatch", "lines_mismatch"):
            q.pop(key, None)
        mark = ""
        want = merged["want_total"]
        if want:
            off = abs(q["total"] - want) / want
            if off > 0.005:
                q["total_mismatch"] = want
                mark += f"  ※ 공시 총액과 {off:.1%} 차이"
        if merged["want_lines"] and merged["want_lines"] != len(rows):
            q["lines_mismatch"] = merged["want_lines"]
            mark += f"  ※ 공시 줄 수 {merged['want_lines']} ≠ {len(rows)}"

        kinds = " + ".join(f"{a['type']}({a['lines']}줄)"
                           for a in merged["applied"])
        print(f"  {q['period']}  정정 {len(accs)}건 반영 → 줄 {len(rows)} · "
              f"종목 {len(held)} · ${q['total']/1e9:,.1f}B   {kinds}{mark}")
        done += 1
    return done, unmerged


def merge_partner_amendments(q: dict, accs: list[str], contact: str, filing_dates, anchor):
    """합친 분기의 정정을 법인별로 적용하고 다시 합칩니다. 못 하면 이유를 돌려줍니다."""
    docs = [(q["accession"], q.get("filed"))] + [(p["accession"], p.get("filed"))
                                                  for p in q.get("partners") or []]
    filers = {ACC_CIK.get(acc, CIK) for acc, _ in docs}
    stray = [a for a in accs if ACC_CIK.get(a, CIK) not in filers]
    if stray:
        return f"{', '.join(stray)} 를 낸 법인의 원본이 이 분기에 없습니다"
    parts, applied, want, lines = [], [], 0, 0
    for acc, filed in docs:
        base, why = one_doc(acc, contact, filed, anchor, UNIT_OF.get(q.get("unit")))
        if not base:
            return f"{acc} 원본을 {why}"
        mine = [a for a in accs if ACC_CIK.get(a, CIK) == ACC_CIK.get(acc, CIK)]
        if mine:
            merged, bad = merge_amendments(base, mine, contact, filing_dates, anchor)
            if bad:
                return bad
            rows, applied = merged["rows"], applied + merged["applied"]
            part_want = merged["want_total"]
        else:
            rows, part_want = base["rows"], base["total"]
        want = want + part_want if want is not None and part_want is not None else None
        lines += len(rows)
        parts.append(fold(rows, 1))
    held, dups = combine(parts)
    q["holdings"], q["lines"] = held, lines
    q["total"] = sum(h["value"] for h in held)
    q["amended_applied"] = applied
    q.pop("merged_dups", None)
    if dups:
        q["merged_dups"] = dups
        if want is not None:
            want -= sum(d["value"] for d in dups)
    q.pop("total_mismatch", None)
    q.pop("lines_mismatch", None)
    if want and abs(q["total"] - want) / want > 0.005:
        q["total_mismatch"] = want
    print(f"  {q['period']}  정정 {len(accs)}건 반영(두 법인 합친 분기) → 종목 {len(held)} · "
          f"${q['total']/1e9:,.1f}B")
    return None


def configure(slug):
    """Select one registered investor without changing parser internals."""
    global CIK, OUT, MANAGER_NAME, PREDECESSORS  # noqa: PLW0603
    investor = one(slug)
    CIK = investor.cik
    OUT = str(investor.output)
    MANAGER_NAME = investor.filing_name
    PREDECESSORS = [c for c, _ in investor.predecessors]
    global MERGE, REPORTERS  # noqa: PLW0603
    MERGE = set(getattr(investor, "merge_overlap", ()) or ())
    REPORTERS = list(getattr(investor, "reported_by", ()) or ())
    return investor


def main(slug=None) -> int:
    investor = configure(slug) if slug else None
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if not contact:
        print("받을 수 없습니다 — 비밀값 SEC_CONTACT 가 없습니다.")
        print("  SEC 는 이름 없는 요청을 거절합니다. 연락처 메일 주소를 밝혀야 합니다.")
        print("  저장소 Settings → Secrets and variables → Actions 에 넣어 주세요.")
        return 1

    # 이미 받아 둔 분기는 다시 받지 않습니다. 공시는 한 번 나오면 바뀌지
    # 않으므로, 분기마다 새 것 하나만 받으면 됩니다.
    old = {}
    prev = None
    # 지난번에 이미 알고 있던 정정 공시. 새로 뜬 것만 알리려고 들고 있습니다.
    known_amend: set[str] = set()
    had_prev = False
    if os.path.exists(OUT):
        try:
            with open(OUT, encoding="utf-8") as f:
                prev = json.load(f)
            saved_raw = str((prev.get("manager") or {}).get("cik") or "")
            saved_cik = saved_raw.zfill(10) if saved_raw else ""
            if saved_cik and saved_cik != CIK:
                print(f"옛 파일의 CIK {saved_cik}가 설정 {CIK}와 다릅니다. "
                      "서로 다른 투자자 자료를 합치지 않습니다.")
                return 1
            old = {q["accession"]: dict(q) for q in prev.get("quarters", [])}
            for q in prev.get("quarters", []):
                known_amend.update(q.get("amended_by") or [])
            had_prev = True
            print(f"이미 갖고 있는 분기 {len(old)}개 · "
                  f"이미 아는 정정 공시 {len(known_amend)}건")
        except Exception as e:                         # noqa: BLE001
            print(f"옛 파일을 읽지 못했습니다. 덮어쓰지 않습니다 — {e}")
            return 1

    filings, amends = list_filings(contact)
    if not filings:
        print("제출 목록을 받지 못했습니다. 아무것도 쓰지 않습니다.")
        return 1
    if investor:
        filings = [f for f in filings if f["period"] >= f"{investor.since}-01-01"]
        amends = [f for f in amends if f["period"] >= f"{investor.since}-01-01"]
    if not filings:
        print("설정한 시작 연도 이후의 공시가 없습니다. 파일을 쓰지 않습니다.")
        return 1
    filing_dates = {f["accession"]: f.get("filed")
                    for f in filings + amends + [p for x in filings for p in x.get("partners") or []]}
    skipped = {f["accession"]: f for f in (prev or {}).get("skipped_filings", [])}
    known_amend.update(skipped)
    print(f"{FORM} {len(filings)}건 ({filings[0]['period']} ~ {filings[-1]['period']})")

    # 정정은 아래 apply_amendments에서 반영합니다. 접수번호도 보존합니다.
    amend_by = {}
    for x in amends:
        amend_by.setdefault(x["period"], []).append(x["accession"])
    print(f"정정 공시({FORM}/A) {len(amends)}건 · {len(amend_by)}개 분기")

    # 제출 목록에서 사라진 접수번호도 기존 기록에서는 보존합니다.
    # 목록은 탐색용이지, 이미 검산해 저장한 과거를 지우라는 명령이 아닙니다.
    saved = dict(old)
    got, failed, prexml = 0, 0, []
    for f in filings:
        keep = old.get(f["accession"])
        if f["accession"] in skipped:
            continue
        # 이미 받은 분기라도 **합칠 짝이 새로 생겼으면** 다시 만듭니다. 두 법인이
        # 같은 분기를 며칠 차이로 내면, 먼저 받은 한쪽만 저장된 채 멈춥니다.
        # 목록에서 짝이 빠진 것은 다시 만들 이유가 아닙니다(이미 합친 것을 지키려고).
        # 다른 운용사가 대신 낸 공시면 그 설정(우리 몫의 파일번호들).
        rep = reporter_of(f)
        if keep:
            have = {p.get("accession") for p in keep.get("partners") or []}
            # 등록부에서 우리 몫의 파일번호를 바꿨으면 그 분기를 다시 고릅니다.
            moved = bool(rep and (keep.get("via") or {}).get("managers") != list(rep.managers))
            if not {p["accession"] for p in f.get("partners") or []} - have and not moved:
                continue
        xml, cover = filing_docs(f["accession"], contact)
        if xml is NO_XML:
            # 고장이 아니라 옛 형식입니다. 따로 셉니다 — 실패로 세면
            # 매주 수십 건이 찍혀 진짜 실패가 묻힙니다.
            prexml.append(f["period"])
            skipped[f["accession"]] = {**f, "reason": "pre-xml"}
            continue
        if not xml:
            failed += 1
            continue
        try:
            rows = rows_of(xml)
        except ET.ParseError as e:
            print(f"    {f['period']} XML 을 읽지 못했습니다 — {e}")
            failed += 1
            continue
        if not rows:
            print(f"    {f['period']} 줄이 하나도 없습니다 — 건너뜁니다")
            failed += 1
            continue
        # 대신 낸 공시는 표 전체가 아니라 **우리 파일번호가 붙은 줄만** 우리 것입니다.
        # 표지에 그 번호가 없거나 그 줄이 하나도 없으면 저장하지 않습니다 — 빈 분기를
        # 저장하면 화면이 '전부 팔았다'고 읽습니다.
        full = rows
        via = None
        if rep:
            rows, seqs = kept_rows(full, cover, rep.managers)
            if not rows:
                print(f"    {f['period']} {rep.filing_name} 공시에서 우리 몫을 못 찾았습니다 — "
                      + (f"표지에 {', '.join(rep.managers)} 이(가) 없습니다" if not seqs
                         else f"순번 {', '.join(seqs)} 이 붙은 줄이 없습니다")
                      + ". 저장하지 않습니다")
                failed += 1
                continue
            via = {"cik": rep.cik, "name": rep.filing_name, "file_number": rep.file_number,
                   "managers": list(rep.managers), "seqs": seqs}
        # 단위를 가릴 자: 이미 알고 있는 **바로 앞 분기**(저장된 것이든 이번에 받은 것이든).
        before = [x for x in saved.values() if x["period"] < f["period"]]
        last = max(before, key=lambda x: x["period"]) if before else None
        anchor = anchor_prices(last["holdings"]) if last else None
        try:
            habit = None
            if last and last.get("filed") and date_scale(last["filed"]) == date_scale(f.get("filed")):
                habit = UNIT_OF.get(last.get("unit"))
            # 금액 단위는 공시 한 건의 성질이라 표 전체로 가립니다.
            scale, ratio = unit_scale(full, f.get("filed"), anchor, habit)
            how = unit_by(full, f.get("filed"), anchor, habit)[1]
        except (TypeError, ValueError):
            print(f"    {f['period']} 제출일이 없어 금액 단위를 정하지 못했습니다")
            failed += 1
            continue
        held = fold(rows, scale)
        ctot, cent = cover_totals(cover)
        want = ctot * scale if ctot else None
        lines = len(rows)
        if via:
            # 표지의 총액·줄 수는 **표 전체**의 것입니다. 거기에 맞춰 본 뒤(받다 만 표가
            # 아닌지), 아래의 우리 몫 검산에는 쓰지 않습니다.
            whole = sum(r["value"] for r in full) * scale
            if want and abs(whole - want) / want > 0.005:
                via["total_mismatch"] = want
            if cent and cent != len(full):
                via["lines_mismatch"] = cent
            via["lines"] = len(full)
            want = cent = None

        # 같은 분기를 예전 번호도 냈으면(애크먼) 그 원문을 받아 합칩니다.
        # 하나라도 못 받으면 반쪽 분기를 저장하지 않고 다음 실행에 다시 받습니다.
        partners, dups, broken = [], [], False
        parts = [held]
        for p in f.get("partners") or []:
            pxml, pcover = filing_docs(p["accession"], contact)
            prows = None
            if pxml and pxml is not NO_XML:
                try:
                    prows = rows_of(pxml)
                except ET.ParseError:
                    prows = None
            if not prows:
                broken = True
                break
            try:
                phabit = None
                if last and last.get("filed") and date_scale(last["filed"]) == date_scale(p.get("filed")):
                    phabit = UNIT_OF.get(last.get("unit"))
                pscale, _ = unit_scale(prows, p.get("filed"), anchor, phabit)
            except (TypeError, ValueError):
                broken = True
                break
            pheld = fold(prows, pscale)
            parts.append(pheld)
            ptot, pcent = cover_totals(pcover)
            want = want + ptot * pscale if want is not None and ptot else None
            lines += len(prows)
            cent = cent + pcent if cent and pcent else None
            partners.append({"accession": p["accession"], "cik": p.get("cik"),
                             "filed": p.get("filed"), "lines": len(prows),
                             "total": sum(h["value"] for h in pheld)})
        if broken:
            print(f"    {f['period']} 같은 분기를 낸 예전 번호의 원문을 받지 못했습니다 — "
                  "이 분기를 저장하지 않습니다")
            failed += 1
            continue
        if partners:
            held, dups = combine(parts)
            if want is not None:
                want -= sum(d["value"] for d in dups)
        total = sum(h["value"] for h in held)

        q = {"period": f["period"], "filed": f["filed"],
             "accession": f["accession"], "lines": lines,
             "unit": "thousands" if scale == 1000 else "usd",
             "total": total, "holdings": held}
        if partners:
            # 이 분기는 두 법인의 공시를 합친 것입니다. 무엇을 합쳤는지 남깁니다.
            q["partners"] = partners
            if dups:
                q["merged_dups"] = dups
        if how != "date":
            # 제출일 규칙과 다르게 읽었다는 사실을 자료에 남깁니다(검산할 수 있게).
            q["unit_by"] = how
        if f.get("cik"):
            # 예전 법인 번호(또는 대신 낸 운용사)로 낸 분기입니다. 어디서 받았는지 남깁니다.
            q["filer_cik"] = f["cik"]
        if via:
            # 다른 운용사의 공시에서 우리 몫만 고른 분기입니다. 누구 공시의 몇 번 순번인지 남깁니다.
            q["via"] = via

        # 우리 합계를 **공시가 스스로 밝힌 총액**과 맞춰 봅니다. 이게 맞으면
        # 줄을 빠뜨리지도, 단위를 잘못 잡지도 않았다는 뜻입니다. 화면을 만들기
        # 전에 이 검산이 통과해야 합니다.
        mark = ""
        if want:
            off = abs(total - want) / want if want else 0
            if off > 0.005:
                q["total_mismatch"] = want
                mark = f"  ※ 공시 총액과 {off:.1%} 차이 (${want/1e9:,.1f}B)"
            else:
                mark = "  ✓"
        if cent and cent != lines:
            q["lines_mismatch"] = cent
            mark += f"  ※ 공시 줄 수 {cent} ≠ {lines}"
        if partners:
            mark += (f"  ⊕ 예전 번호 공시 {len(partners)}건과 합침"
                     + (f" (중복 {len(dups)}줄 뺌)" if dups else ""))
        if via:
            mark += (f"  ⊂ {via['name']} 공시 {len(full)}줄 중 순번 {', '.join(via['seqs'])}"
                     + ("  ✓" if "total_mismatch" not in via and "lines_mismatch" not in via
                        else "  ※ 그 공시의 표가 표지와 다릅니다"))
        if f["period"] in amend_by:
            mark += "  ※ 정정 공시 있음"

        # 짝으로 합친 공시를 앞서 따로 저장해 둔 기록이 있으면 지웁니다 — 안 지우면
        # 같은 분기가 단독 한 건과 합친 한 건, 두 번 남습니다.
        for p in partners:
            saved.pop(p["accession"], None)
        saved[f["accession"]] = q
        got += 1
        print(f"  {f['period']}  줄 {lines:>4} → 종목 {len(held):>3}  "
              f"금액÷주식수 {ratio:>8.2f} ({'천달러' if scale == 1000 else '달러'})  "
              f"합계 ${total/1e9:,.1f}B{mark}")

    if prexml:
        print(f"\nXML 이전 형식이라 건너뛴 분기 {len(prexml)}개 "
              f"({prexml[0]} ~ {prexml[-1]}) — 고장이 아닙니다.")
        print("  EDGAR 가 13F 에 XML 을 요구하기 전이라 텍스트 문서입니다.")
        print("  docs/masters-13f.md 의 'XML 이전' 항목을 보세요.")

    quarters = list(saved.values())
    if not quarters:
        print("받은 분기가 하나도 없습니다. 파일을 쓰지 않습니다.")
        return 1

    # 한 분기도 못 받았을 때 반쪽짜리 파일을 올리지 않는 장치입니다
    # (fetch_long.py 와 같은 생각 — CLAUDE.md 3번).
    if failed and not got:
        print(f"새로 받은 것이 없고 {failed}건 실패했습니다. 파일을 쓰지 않습니다.")
        return 1

    quarters.sort(key=lambda q: q["period"])

    # 정정 표시는 **이미 받아 둔 분기에도 매번 다시 붙입니다.** 예전에는 새로
    # 내려받는 분기에만 붙였는데, 공시는 한 번 받으면 다시 안 받으므로
    # **나중에 뜬 정정이 파일에 영영 안 적혔습니다.** 그래서 같은 정정을 매주
    # '새 것'으로 알리는 상태였습니다(시험에서 잡았습니다).
    # 목록에서 빠졌다는 이유로 이미 확인한 정정 접수번호는 지우지 않습니다.
    for q in quarters:
        got_a = amend_by.get(q["period"])
        if got_a:
            q["amended_by"] = list(dict.fromkeys([*(q.get("amended_by") or []), *got_a]))

    # 정정을 **실제 수치에 반영합니다.** 표시만 해 두던 것을 2026-09-20 에
    # 바꿨습니다 — 원문 8건을 받아 보니 표지가 종류를 명시하고 있었습니다.
    # 이미 반영한 분기는 다시 받지 않으므로 평소 실행에서는 아무 일도 안 합니다.
    merged_n, unmerged = apply_amendments(quarters, contact, filing_dates)
    if merged_n:
        print(f"정정을 반영한 분기 {merged_n}개")

    # ── 13F-NT: "내 보유는 다른 운용사가 신고한다" ─────────────────────
    # 직접 내던 투자자가 13F-NT 로 바꾸면 그 분기는 우리 번호의 13F-HR 목록에서
    # 조용히 사라집니다(오크트리 2026년 3분기 — 한 달 동안 몰랐습니다). 그래서
    # 새 13F-NT 는 표지에서 대신 신고한 곳을 읽어 기록하고, 등록부에 그 운용사가
    # 그 분기부터 정해져 있지 않으면 알립니다. 한 번 기록한 것은 다시 받지 않습니다.
    notices = {n["accession"]: n for n in (prev or {}).get("notices", []) if n.get("accession")}
    since_cut = f"{investor.since}-01-01" if investor else ""
    fresh_nt, nt_failed = [], []
    for n in NOTICES:
        if not n.get("accession") or n["accession"] in notices or (n.get("period") or "") < since_cut:
            continue
        cover = get(f"https://www.sec.gov/Archives/edgar/data/{int(CIK)}/"
                    f"{n['accession'].replace('-', '')}/primary_doc.xml", contact)
        if not cover:
            print(f"    {n['period']} 13F-NT 표지를 받지 못했습니다: {n['accession']}")
            nt_failed.append(n["period"])
            continue
        reps = [{k: r[k] for k in ("file_number", "name") if r.get(k)}
                for r in reporting_managers(cover)]
        rep = None
        for r in REPORTERS:
            if r.start <= n["period"]:
                rep = r
        covered = bool(rep and any(file_key(x.get("file_number")) == file_key(rep.file_number)
                                   for x in reps))
        rec = {"period": n["period"], "filed": n.get("filed"), "accession": n["accession"],
               "form": n.get("form"), "reporters": reps, "covered": covered}
        notices[n["accession"]] = rec
        print(f"  {n['period']}  13F-NT {n['accession']} — 대신 신고: "
              + (", ".join(f"{x.get('name')} ({x.get('file_number')})" for x in reps) or "표지에 없음")
              + (f"  ✓ {rep.filing_name} 공시에서 이어 받음" if covered else "  ※ 이어 받을 곳이 정해지지 않음"))
        if not covered:
            fresh_nt.append(rec)

    doc = {
        "updated": prev.get("updated") if prev else None,
        "source": "SEC Form 13F-HR (public domain)",
        "manager": {"cik": CIK, "name": MANAGER_NAME,
                    **({"predecessors": PREDECESSORS} if PREDECESSORS else {}),
                    **({"reported_by": [{"cik": r.cik, "name": r.filing_name,
                                         "file_number": r.file_number, "from": r.start,
                                         "managers": list(r.managers)} for r in REPORTERS]}
                       if REPORTERS else {})},
        "note": ("value in USD; rows folded by cusip. 13F shows US-listed long "
                 "positions only, filed 45 days after quarter end."),
        "quarters": quarters,
    }
    if notices:
        doc["notices"] = sorted(notices.values(), key=lambda n: (n["period"], n["accession"]))
    # 원본이 텍스트라 제외한 분기의 정정도 한 번 확인해 기록합니다.
    # 통신 실패·새 XML 정정은 제외 처리하지 않습니다.
    skipped_periods = {f["period"] for f in skipped.values()}
    saved_periods = {q["period"] for q in quarters}
    for f in amends:
        if (f["period"] in skipped_periods and f["period"] not in saved_periods
                and f["accession"] not in skipped):
            xml, _ = filing_docs(f["accession"], contact)
            if xml is NO_XML:
                skipped[f["accession"]] = {**f, "reason": "pre-xml"}
            elif xml:
                # 원본은 텍스트라 건너뛰었는데 정정만 XML 로 나온 경우입니다
                # (오크트리 2013-03-31 — 원본 2013-05, 정정은 XML 이 의무가 된 뒤).
                # 덧붙일 원본이 없으니 합칠 수 없고, 매주 다시 받아도 답이 같습니다.
                # 실패로 세면 매주 빨간불이 켜져 진짜 실패가 묻힙니다(6-2).
                skipped[f["accession"]] = {**f, "reason": "original-pre-xml"}
                print(f"    {f['period']} 정정은 XML 인데 원본이 텍스트라 합치지 않습니다: {f['accession']}")
            else:
                failed += 1
                print(f"    {f['period']} 정정 원문을 받지 못했습니다: {f['accession']}")
    if skipped:
        doc["skipped_filings"] = sorted(skipped.values(), key=lambda f: (f["period"], f["accession"]))
    if doc != prev:
        doc["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        # 쓰는 도중 멈춰도 이전 JSON 은 완전한 상태로 남겨 둡니다.
        tmp = OUT + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, OUT)
    else:
        print("공시 내용에 변화 없음 — 파일과 갱신 시각을 그대로 둡니다.")

    size = os.path.getsize(OUT)
    bad = [q for q in quarters if "total_mismatch" in q or "lines_mismatch" in q]
    amended = [q for q in quarters if "amended_by" in q]
    print(f"\n{OUT}  분기 {len(quarters)}개 · 새로 받은 것 {got}개 · "
          f"실패 {failed}개 · XML 이전 {len(prexml)}개 · {size:,} bytes")
    print(f"공시 총액과 어긋나는 분기: {len(bad)}개" +
          (f" — {', '.join(q['period'] for q in bad)}" if bad else " (전부 일치)"))
    if amended:
        # 예전에는 **합쳐 놓고도** `원본 숫자를 쓰는 중` 이라고 찍었습니다.
        # 반영한 것과 못 한 것을 갈라 적습니다.
        done_q = [q for q in amended if q.get("amended_applied")]
        raw_q = [q for q in amended if not q.get("amended_applied")]
        print(f"정정 공시가 있는 분기 {len(amended)}개"
              + (f" · 반영함 {len(done_q)}개" if done_q else "")
              + (f" · 원본 숫자 그대로 {len(raw_q)}개 "
                 f"({', '.join(q['period'] for q in raw_q)})" if raw_q else ""))
    # ── 새로 뜬 정정 공시를 알립니다 ────────────────────────────────
    # 정정은 이제 **자동으로 반영됩니다**(`apply_amendments`). 그래도 알립니다 —
    # 값이 바뀌었다는 사실 자체를 사람이 알아야 하고, 합치지 못한 경우
    # (표지에 종류가 없거나 2013년 이전 텍스트)에는 그 분기가 원본 숫자로
    # 남기 때문입니다.
    #
    # 처음 받는 실행(옛 파일이 없음)에서는 알리지 않습니다 — 28년치가 통째로
    # '새 정정'으로 잡혀 알림이 의미를 잃습니다.
    fresh = [x for x in amends if x["accession"] not in known_amend]
    applied = {a.get("accession"): a for q in quarters for a in (q.get("amended_applied") or [])}
    # 대신 낸 곳의 정정 중 **우리 몫이 한 줄도 없는 추가분**은 우리 화면과 무관합니다.
    # 브룩필드는 자기 몫의 비공개 해제를 여러 건 한꺼번에 냅니다(정정 109건 — 정찰
    # 2026-12-20). 그것까지 알리면 알림이 소음이 됩니다(CLAUDE.md 6-2).
    quiet = [x for x in fresh if x.get("via")
             and (applied.get(x["accession"]) or {}).get("type") == AMEND_NEW
             and (applied.get(x["accession"]) or {}).get("lines") == 0]
    if quiet:
        print(f"\n대신 낸 곳의 정정 {len(quiet)}건은 우리 몫 줄이 없어 알리지 않습니다: "
              + ", ".join(x["accession"] for x in quiet))
    # 이번 실행에서 **처음 저장하는 분기**에 딸린 정정을 합쳤으면 알리지 않습니다 —
    # 고치기 전 숫자를 화면에 낸 적이 없으니 '정정' 소식이 아닙니다. 못 합친 것은
    # 그대로 알립니다(그 분기가 원본 숫자로 남아 있으므로).
    before_periods = {q["period"] for q in (prev or {}).get("quarters", [])}
    born = [x for x in fresh if x["period"] not in before_periods and x["accession"] in applied]
    if born:
        print(f"\n새로 받은 분기에 딸린 정정 {len(born)}건은 처음부터 반영해 알리지 않습니다: "
              + ", ".join(x["accession"] for x in born))
    fresh = [x for x in fresh if x not in quiet and x not in born]
    if fresh and had_prev:
        label = investor.name["ko"] if investor else "버크셔 해서웨이"
        applied_all = set(applied)
        stuck = [x for x in fresh if x["accession"] not in applied_all]
        lines = [f"{label} 13F 정정 공시(13F-HR/A) {len(fresh)}건이 새로 떴습니다.",
                 "",
                 (f"{len(fresh) - len(stuck)}건은 화면 수치에 반영했습니다."
                  if len(stuck) < len(fresh) else "반영한 것은 없습니다."),
                 (f"{len(stuck)}건은 합치지 못해 그 분기가 원본 숫자로 남아 "
                  "있습니다 — 열어 보셔야 합니다." if stuck else
                  "합치지 못한 것은 없습니다."),
                 ""]
        for x in sorted(fresh, key=lambda v: v["period"]):
            acc = x["accession"]
            rep = reporter_of(x)
            who = ""
            if rep:
                got_lines = (applied.get(acc) or {}).get("lines")
                who = (f"  ({rep.filing_name} 가 낸 정정"
                       + (f" · 우리 몫 {got_lines}줄" if got_lines is not None else "") + ")")
            lines.append(f"  {x['period']}  냄 {x['filed']}  {acc}{who}")
            lines.append(f"    https://www.sec.gov/Archives/edgar/data/"
                         f"{int(ACC_CIK.get(acc, CIK))}/{acc.replace('-', '')}/")
        with open(ALERT, "a", encoding="utf-8") as f:
            if f.tell():
                f.write("\n")
            f.write("\n".join(lines) + "\n")
        print(f"\n*** 새 정정 공시 {len(fresh)}건 — {ALERT} 를 남겼습니다 ***")
        for ln in lines[5:]:
            print(ln)
    elif fresh:
        print(f"\n정정 공시 {len(fresh)}건이 있지만 첫 실행이라 알리지 않습니다.")
    else:
        print("\n새로 뜬 정정 공시 없음")

    # 이어 받을 곳이 정해지지 않은 13F-NT — 그 분기부터 화면이 멈추므로 알립니다.
    # 가진 마지막 분기보다 옛 분기의 13F-NT 는 알리지 않습니다: 화면은 멈추지 않고
    # 그 분기만 빠진 것이며, 화면이 이미 '직전 공시가 바로 앞 분기가 아니다'라고
    # 밝힙니다. 13F-NT 를 처음 읽는 날 투자자마다 옛 것이 한꺼번에 울리지도 않습니다.
    newest = quarters[-1]["period"] if quarters else ""
    stops = [n for n in fresh_nt if n["period"] > newest]
    old_nt = [n for n in fresh_nt if n["period"] <= newest]
    if old_nt:
        print(f"\n옛 분기 13F-NT {len(old_nt)}건 — 그 뒤 분기가 있어 알리지 않습니다: "
              + ", ".join(n["period"] for n in old_nt))
    if stops and had_prev:
        label = investor.name["ko"] if investor else "버크셔 해서웨이"
        lines = [f"{label} — 13F 대신 13F-NT 를 냈습니다.",
                 "직접 공시하지 않고 다른 운용사가 대신 신고한다는 뜻입니다.", ""]
        for n in stops:
            lines.append(f"  {n['period']} 분기 · 냄 {n['filed']} · {n['accession']}")
            lines.append("    대신 신고: " + (", ".join(f"{x.get('name')} ({x.get('file_number')})"
                                                  for x in n["reporters"]) or "표지에 없음"))
            lines.append(f"    https://www.sec.gov/Archives/edgar/data/{int(CIK)}/"
                         f"{n['accession'].replace('-', '')}/")
        lines += ["", "이 분기부터 화면이 멈춥니다. 어느 공시에서 이어 받을지 정해야 합니다",
                  "(data/titans/investors.json 의 reported_by — CLAUDE.md 9-3 오크트리)."]
        with open(NOTICE_ALERT, "a", encoding="utf-8") as f:
            if f.tell():
                f.write("\n")
            f.write("\n".join(lines) + "\n")
        print(f"\n*** 이어 받을 곳이 없는 13F-NT {len(stops)}건 — {NOTICE_ALERT} 를 남겼습니다 ***")
    elif stops:
        print(f"\n13F-NT {len(stops)}건이 있지만 첫 실행이라 알리지 않습니다.")

    last = quarters[-1]
    print(f"가장 최근 {last['period']}: 종목 {len(last['holdings'])}개 · "
          f"${last['total']/1e9:,.1f}B")
    for h in last["holdings"][:10]:
        print(f"    {h['name'][:34]:<34} ${h['value']/1e9:>7.2f}B  "
              f"{h['shares']:>14,}주  줄{h['lines']}")

    # ── 반쪽짜리 실행은 **빨간불로 끝냅니다** ─────────────────────────
    # 예전에는 `failed and not got` 일 때만 실패였습니다. 즉 **한 분기라도
    # 성공하면** 나머지가 실패해도 종료코드 0 이었고, 빠진 분기가 있는 JSON 이
    # 조용히 커밋됐습니다. 그러면 화면이 두 분기치 증감을 `이번 분기` 라고
    # 적습니다(9-3-1 의 '빠진 분기' 항목).
    #
    # **받은 것은 그대로 저장한 뒤에** 실패로 끝냅니다 — 6-2 의 "데이터를 먼저
    # 커밋하고 그 뒤에 본다"와 같은 순서이고, 워크플로의 저장 단계가
    # `if: always()` 라 이 종료코드가 자료를 막지 않습니다.
    why = []
    if failed:
        why.append(f"원문을 못 받은 분기 {failed}개")
    if unmerged:
        why.append(f"정정을 못 합친 분기 {len(unmerged)}개 — {', '.join(unmerged)}")
    if nt_failed:
        why.append(f"13F-NT 표지를 못 받은 분기 {len(nt_failed)}개 — {', '.join(nt_failed)}")
    if why:
        print("\n*** 반쪽짜리 실행입니다: " + " · ".join(why) + " ***")
        print("    받은 것은 저장했습니다. 빠진 분기는 다음 실행에서 다시 받습니다.")
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--investor", default="berkshire")
    sys.exit(main(parser.parse_args().investor))
