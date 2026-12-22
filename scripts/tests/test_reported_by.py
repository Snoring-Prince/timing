"""다른 운용사가 대신 낸 13F 에서 투자자 몫만 이어 받기 — 오크트리 → 브룩필드(2026년 3분기~).

python -m unittest discover -s scripts/tests -p 'test_*.py'

SEC 요청 없이 돕니다. 아래 원문 조각은 러너 정찰(Probe Titans 50602987434,
2026-12-20)의 로그를 **글자 그대로** 옮긴 것입니다 — 짐작한 모양으로 짠 검사는
짐작을 검사할 뿐입니다(CLAUDE.md 9-3 ASML). 13F-NT 표지의 서명자 이름과
전화번호만 가렸습니다(읽는 칸이 아닙니다).
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
ROOT = SCRIPTS.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fetch_13f as fetch  # noqa: E402
import watch_13f as watch  # noqa: E402
from titans.registry import Reporter, load, one  # noqa: E402


# ── 원문 그대로 ────────────────────────────────────────────────────────
# 오크트리 13F-NT(2026-09-30 분기, 2026-11-17 제출)의 표지.
NT_COVER = """<?xml version="1.0" encoding="UTF-8"?>
<edgarSubmission xsi:schemaLocation="http://www.sec.gov/edgar/thirteenffiler eis_13F_Filer.xsd" xmlns:ns1="http://www.sec.gov/edgar/common" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns="http://www.sec.gov/edgar/thirteenffiler">
  <schemaVersion>X0202</schemaVersion>
  <headerData>
    <submissionType>13F-NT</submissionType>
    <filerInfo>
      <liveTestFlag>LIVE</liveTestFlag>
      <flags/>
      <filer>
        <credentials>
          <cik>0000949509</cik>
          <ccc>XXXXXXXX</ccc>
        </credentials>
      </filer>
      <periodOfReport>09-30-2026</periodOfReport>
    </filerInfo>
  </headerData>
  <formData>
    <coverPage>
      <reportCalendarOrQuarter>09-30-2026</reportCalendarOrQuarter>
      <isAmendment>false</isAmendment>
      <filingManager>
        <name>OAKTREE CAPITAL MANAGEMENT LP</name>
        <address>
          <ns1:street1>333 S GRAND AVE 28TH FL</ns1:street1>
          <ns1:city>LOS ANGELES</ns1:city>
          <ns1:stateOrCountry>CA</ns1:stateOrCountry>
          <ns1:zipCode>90071</ns1:zipCode>
        </address>
      </filingManager>
      <reportType>13F NOTICE</reportType>
      <form13FFileNumber>028-05050</form13FFileNumber>
      <otherManagersInfo>
        <otherManager>
          <form13FFileNumber>028-14349</form13FFileNumber>
          <name>Brookfield Corp</name>
        </otherManager>
        <otherManager>
          <form13FFileNumber>028-17598</form13FFileNumber>
          <name>Russell Investments Group, Ltd.</name>
        </otherManager>
        <otherManager>
          <form13FFileNumber>028-17875</form13FFileNumber>
          <name>Hartree Partners, LP</name>
        </otherManager>
      </otherManagersInfo>
      <provideInfoForInstruction>N</provideInfoForInstruction>
    </coverPage>
    <signatureBlock>
      <name>Signer Name</name>
      <title>Managing Director and Chief Compliance Officer</title>
      <phone>000-000-0000</phone>
      <signature>s/Signer Name</signature>
      <city>Los Angeles</city>
      <stateOrCountry>CA</stateOrCountry>
      <signatureDate>11-10-2026</signatureDate>
    </signatureBlock>
  </formData>
</edgarSubmission>"""

# 브룩필드 2026-09-30 표지의 '함께 실린 운용사' 중 오크트리 두 칸(순번 7·8).
OUR_SEQS = """<otherManager2>
          <sequenceNumber>7</sequenceNumber>
          <otherManager>
            <form13FFileNumber>028-05050</form13FFileNumber>
            <crdNumber>000106793</crdNumber>
            <secFileNumber>801-48923</secFileNumber>
            <name>Oaktree Capital Management, L.P.</name>
          </otherManager>
        </otherManager2>
<otherManager2>
          <sequenceNumber>8</sequenceNumber>
          <otherManager>
            <form13FFileNumber>028-21340</form13FFileNumber>
            <crdNumber>000290193</crdNumber>
            <secFileNumber>801-112570</secFileNumber>
            <name>Oaktree Fund Advisors, LLC</name>
          </otherManager>
        </otherManager2>"""

# 같은 표지의 otherManagersInfo — 반대 방향('브룩필드 몫을 대신 신고한 곳')이라 우리 순번이 아닙니다.
REPORTED_FOR_US = """<otherManagersInfo>
        <otherManager>
          <form13FFileNumber>028-05050</form13FFileNumber>
          <crdNumber>000106793</crdNumber>
          <secFileNumber>801-49023</secFileNumber>
          <name>Oaktree Capital Management, L.P.</name>
        </otherManager>
        <otherManager>
          <form13FFileNumber>028-21340</form13FFileNumber>
          <crdNumber>000290193</crdNumber>
          <secFileNumber>801-112570</secFileNumber>
          <name>Oaktree Fund Advisors, LLC</name>
        </otherManager>
      </otherManagersInfo>"""

# 브룩필드 표의 첫머리(이름공간).
TABLE_OPEN = """<informationTable xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">"""

# 순번 7(오크트리 캐피털 매니지먼트)이 붙은 첫 줄 — 전환사채(PRN).
ROW_AEROVIRONMENT = """<infoTable>
    <nameOfIssuer>AEROVIRONMENT INC</nameOfIssuer>
    <titleOfClass>CONVERTIBLE BOND</titleOfClass>
    <cusip>008073AA6</cusip>
    <value>12449004</value>
    <shrsOrPrnAmt>
      <sshPrnamt>14031000</sshPrnamt>
      <sshPrnamtType>PRN</sshPrnamtType>
    </shrsOrPrnAmt>
    <investmentDiscretion>DFND</investmentDiscretion>
    <otherManager>7</otherManager>
    <votingAuthority>
      <Sole>0</Sole>
      <Shared>14031000</Shared>
      <None>0</None>
    </votingAuthority>
  </infoTable>"""

# 순번 8(오크트리 펀드 어드바이저스)이 붙은 첫 줄.
ROW_ALVOTECH = """<infoTable>
    <nameOfIssuer>ALVOTECH SA</nameOfIssuer>
    <titleOfClass>COMMON STOCK</titleOfClass>
    <cusip>L01800108</cusip>
    <value>851689</value>
    <shrsOrPrnAmt>
      <sshPrnamt>146843</sshPrnamt>
      <sshPrnamtType>SH</sshPrnamtType>
    </shrsOrPrnAmt>
    <investmentDiscretion>DFND</investmentDiscretion>
    <otherManager>8</otherManager>
    <votingAuthority>
      <Sole>0</Sole>
      <Shared>76023</Shared>
      <None>0</None>
    </votingAuthority>
  </infoTable>"""

# 브룩필드가 하루 뒤(2026-11-18) 낸 정정의 종류 칸 — 전체를 다시 적었습니다.
RESTATEMENT_INFO = """<amendmentInfo>
        <amendmentType>RESTATEMENT</amendmentType>
        <confDeniedExpired>false</confDeniedExpired>
      </amendmentInfo>"""

OAKTREE, BROOKFIELD = "0000949509", "0001001085"
NT_ACC = "0001193125-26-464327"
BK_Q2, BK_Q3, BK_Q3A = "0001193125-26-352024", "0001193125-26-464328", "0001193125-26-467250"
MANAGERS = ("028-05050", "028-21340")
REPORTER = Reporter(BROOKFIELD, "Brookfield Corp", "028-14349", "2026-09-30", MANAGERS)

# 브룩필드 표지의 나머지 순번(1~6, 브룩필드 자신의 운용사들) — 정찰이 찍은 번호·이름으로
# 위 원문 칸과 같은 모양을 만든 것입니다.
BROOKFIELD_OWN = [
    ("1", "028-13826", "Brookfield Public Securities Group LLC"),
    ("2", "028-16270", "Brookfield Asset Management Private Institutional Capital Adviser US, LLC"),
    ("3", "028-14362", "Brookfield Asset Management Private Institutional Capital Adviser (Canada), LLC"),
    ("4", "028-17298", "Brookfield Asset Management Private Institutional Capital Adviser (Private Equity), LLC"),
    ("5", "028-21426", "BAM Credit and Insurance Solutions Advisor LLC"),
    ("6", "028-23148", "Brookfield Renewable Energy Group LLC"),
]


def om2(seq, number, name):
    return (f"<otherManager2>\n          <sequenceNumber>{seq}</sequenceNumber>\n"
            f"          <otherManager>\n            <form13FFileNumber>{number}</form13FFileNumber>\n"
            f"            <name>{name}</name>\n          </otherManager>\n        </otherManager2>")


def row(name, cusip, shares, value, tag=None, kind="SH", title="COMMON STOCK"):
    """원문 줄(ROW_ALVOTECH)과 같은 모양의 한 줄. tag 가 None 이면 순번 칸이 없습니다."""
    other = f"\n    <otherManager>{tag}</otherManager>" if tag is not None else ""
    return (f"<infoTable>\n    <nameOfIssuer>{name}</nameOfIssuer>\n"
            f"    <titleOfClass>{title}</titleOfClass>\n    <cusip>{cusip}</cusip>\n"
            f"    <value>{value}</value>\n    <shrsOrPrnAmt>\n      <sshPrnamt>{shares}</sshPrnamt>\n"
            f"      <sshPrnamtType>{kind}</sshPrnamtType>\n    </shrsOrPrnAmt>\n"
            f"    <investmentDiscretion>DFND</investmentDiscretion>{other}\n"
            f"    <votingAuthority>\n      <Sole>0</Sole>\n      <Shared>{shares}</Shared>\n"
            f"      <None>0</None>\n    </votingAuthority>\n  </infoTable>")


BROOKFIELD_ONLY = [
    row("BROOKFIELD ASSET MANAGEMENT LTD", "113004105", 1_000_000_000, 55_000_000_000),
    row("Targa Resources Corp", "87612G101", 2_000_000, 400_000_000, "1"),
    row("FIXTURE PRIVATE EQUITY CO", "999999999", 10_000_000, 2_300_000_000, "4"),
]


def q3_rows(restated=False):
    """브룩필드 2026-09-30 표 — 오크트리 몫(순번 7·8) 여덟 줄과 브룩필드 자신의 세 줄.
    주식 수는 정찰이 찍은 값이고, 전체를 다시 적은 정정은 두 줄의 금액이 다릅니다."""
    return BROOKFIELD_ONLY + [
        row("EXPAND ENERGY CORP", "165167735", 5_237_477, 460_000_000 if restated else 440_400_000, "7"),
        row("TORM PLC", "G89479102", 6_329_874, 252_000_000 if restated else 240_900_000, "7"),
        row("ANGLOGOLD ASHANTI PLC", "G0378L100", 3_060_953, 287_560_000, "7"),
        row("ANGLOGOLD ASHANTI PLC", "G0378L100", 173_975, 16_340_000, "8"),
        row("BARRICK MINING CORP", "06849F108", 1_642_668, 66_830_000, "7"),
        row("BARRICK MINING CORP", "06849F108", 139_420, 5_670_000, "8"),
        ROW_AEROVIRONMENT,
        ROW_ALVOTECH,
    ]


def table(rows):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n' + TABLE_OPEN + "\n  "
            + "\n  ".join(rows) + "\n</informationTable>").encode()


def cover(rows, *, ours=True, amend=None, period="09-30-2026"):
    """브룩필드 표지. 우리 순번 칸(OUR_SEQS)·otherManagersInfo·amendmentInfo 는 원문 그대로."""
    values = [int(re.search(r"<value>(\d+)</value>", r).group(1)) for r in rows]
    seqs = [om2(*s) for s in BROOKFIELD_OWN] + ([OUR_SEQS] if ours else [])
    info = ("\n      <isAmendment>true</isAmendment>\n      <amendmentNo>1</amendmentNo>\n      "
            + RESTATEMENT_INFO.replace("RESTATEMENT", amend) if amend
            else "\n      <isAmendment>false</isAmendment>")
    kind = "13F HOLDINGS REPORT" if amend else "13F COMBINATION REPORT"
    others = "" if amend else "\n      " + REPORTED_FOR_US
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<edgarSubmission xmlns:ns1="http://www.sec.gov/edgar/common" xmlns="http://www.sec.gov/edgar/thirteenffiler">
  <headerData>
    <submissionType>{'13F-HR/A' if amend else '13F-HR'}</submissionType>
    <filerInfo><periodOfReport>{period}</periodOfReport></filerInfo>
  </headerData>
  <formData>
    <coverPage>
      <reportCalendarOrQuarter>{period}</reportCalendarOrQuarter>{info}
      <filingManager><name>BROOKFIELD Corp /ON/</name></filingManager>
      <reportType>{kind}</reportType>
      <form13FFileNumber>028-14349</form13FFileNumber>{others}
    </coverPage>
    <summaryPage>
      <otherIncludedManagersCount>{len(seqs)}</otherIncludedManagersCount>
      <tableEntryTotal>{len(values)}</tableEntryTotal>
      <tableValueTotal>{sum(values)}</tableValueTotal>
      <otherManagers2Info>
        {chr(10).join(seqs)}
      </otherManagers2Info>
    </summaryPage>
  </formData>
</edgarSubmission>""".encode()


def submissions(rows, files=()):
    return json.dumps({"filings": {"recent": {
        "form": [r[0] for r in rows], "reportDate": [r[1] for r in rows],
        "filingDate": [r[2] for r in rows], "accessionNumber": [r[3] for r in rows]},
        **({"files": list(files)} if files else {})}}).encode()


# 브룩필드의 옛 목록 조각 — 시작 분기 전에 끝나므로 받으면 안 됩니다. 흉내 SEC 는 이 주소에
# 답하지 않아서(None), 받으러 가면 목록 전체가 실패하고 수집 검사가 깨집니다.
BROOKFIELD_OLD_PAGE = {"name": "CIK0001001085-submissions-001.json",
                       "filingFrom": "2019-01-02", "filingTo": "2026-08-14"}


def digits(acc):
    return acc.replace("-", "")


class FakeSec:
    """SEC 흉내 — 제출 목록·목차·표·표지. 물은 주소를 모아 둡니다."""

    def __init__(self, book, *, own_extra=(), brookfield=None, docs=None, nt_cover=None,
                 nt_extra=None):
        own = [("13F-HR", q["period"], q["filed"], q["accession"]) for q in book["quarters"]]
        own += [("13F-HR/A", q["period"], q["filed"], a)
                for q in book["quarters"] for a in q.get("amended_by", [])]
        own += [("13F-NT", "2026-09-30", "2026-11-17", NT_ACC), *own_extra]
        if brookfield is None:
            brookfield = [("13F-HR/A", "2026-09-30", "2026-11-18", BK_Q3A),
                          ("13F-HR", "2026-09-30", "2026-11-17", BK_Q3),
                          ("13F-HR", "2026-06-30", "2026-08-14", BK_Q2),
                          # 브룩필드 자기 옛 분기의 정정 — 시작 분기 앞이라 보지 않습니다.
                          ("13F-HR/A", "2025-03-31", "2025-08-14", "0001193125-25-000001")]
        self.subs = {OAKTREE: submissions(list(reversed(own))),
                     BROOKFIELD: submissions(brookfield, [BROOKFIELD_OLD_PAGE])}
        self.docs = {digits(BK_Q2): (table(BROOKFIELD_ONLY), cover(BROOKFIELD_ONLY, ours=False,
                                                                     period="06-30-2026")),
                     digits(BK_Q3): (table(q3_rows()), cover(q3_rows())),
                     digits(BK_Q3A): (table(q3_rows(True)), cover(q3_rows(True), amend="RESTATEMENT"))}
        self.docs.update(docs or {})
        self.nt_cover = NT_COVER.encode() if nt_cover is None else nt_cover
        self.nt = {digits(NT_ACC): self.nt_cover,
                   **{digits(a): c for a, c in (nt_extra or {}).items()}}
        self.asked = []

    def __call__(self, url, contact, tries=3):
        self.asked.append(url)
        for cik, body in self.subs.items():
            if url.endswith(f"CIK{cik}.json"):
                return body
        acc = url.rstrip("/").split("/")[-2]
        if acc in self.nt and url.endswith("/primary_doc.xml"):
            return self.nt[acc]
        if acc not in self.docs:
            return None
        if url.endswith("/index.json"):
            return json.dumps({"directory": {"item": [
                {"name": "primary_doc.xml", "size": "900"},
                {"name": "infotable.xml", "size": "9000"}]}}).encode()
        if url.endswith("/infotable.xml"):
            return self.docs[acc][0]
        if url.endswith("/primary_doc.xml"):
            return self.docs[acc][1]
        return None

    def fetched(self, acc):
        return any(f"/{digits(acc)}/" in u for u in self.asked)


class ReportedByCollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "oaktree.json"
        self.alert = self.dir / "amend-alert.txt"
        self.notice = self.dir / "notice-alert.txt"
        self.book = json.loads((ROOT / "data/titans/oaktree.json").read_text(encoding="utf-8"))
        # 이 검사는 직접 낸 마지막 분기(2026-06-30)까지의 책에서 출발합니다.
        self.book["quarters"] = [q for q in self.book["quarters"] if q["period"] <= "2026-06-30"]
        self.book.pop("notices", None)
        self.out.write_text(json.dumps(self.book), encoding="utf-8")

    def investor(self, reporters=(REPORTER,)):
        return SimpleNamespace(slug="oaktree", cik=OAKTREE, filing_name="Oaktree Capital Management LP",
                               output=self.out, since=2013, predecessors=(),
                               name={"ko": "오크트리 캐피털", "en": "Oaktree Capital"},
                               reported_by=tuple(reporters))

    def run_fetch(self, sec, reporters=(REPORTER,)):
        with patch.dict(os.environ, {"SEC_CONTACT": "fixture-only"}), \
                patch.object(fetch, "one", return_value=self.investor(reporters)), \
                patch.object(fetch, "ALERT", str(self.alert)), \
                patch.object(fetch, "NOTICE_ALERT", str(self.notice)), \
                patch.object(fetch, "get", side_effect=sec), \
                patch.object(fetch, "ACC_CIK", {}), \
                patch.multiple(fetch, CIK=fetch.CIK, OUT=fetch.OUT, MANAGER_NAME=fetch.MANAGER_NAME,
                               PREDECESSORS=fetch.PREDECESSORS, MERGE=fetch.MERGE,
                               REPORTERS=fetch.REPORTERS, NOTICES=fetch.NOTICES), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            code = fetch.main("oaktree")
        return code, json.loads(self.out.read_text(encoding="utf-8")), log.getvalue()

    def test_oaktree_rows_continue_from_brookfield_after_the_13f_nt(self):
        sec = FakeSec(self.book)
        code, book, log = self.run_fetch(sec)
        self.assertEqual(code, 0, log)
        # 직접 내던 53분기는 한 글자도 안 바뀝니다.
        self.assertEqual(book["quarters"][:-1], self.book["quarters"])
        q = book["quarters"][-1]
        self.assertEqual((q["period"], q["accession"], q["filed"]), ("2026-09-30", BK_Q3, "2026-11-17"))
        self.assertEqual(q["filer_cik"], BROOKFIELD)
        self.assertEqual(q["via"], {"cik": BROOKFIELD, "name": "Brookfield Corp",
                                    "file_number": "028-14349", "managers": list(MANAGERS),
                                    "seqs": ["7", "8"], "lines": 11})
        held = {h["cusip"]: h for h in q["holdings"]}
        # 순번 7·8 줄만 — 브룩필드 자신의 줄(빈칸·1·4)은 하나도 없습니다.
        self.assertEqual(set(held), {"165167735", "G89479102", "G0378L100", "06849F108",
                                     "008073AA6", "L01800108"})
        # 같은 종목의 두 운용사(7·8) 몫은 더합니다 — 직접 낼 때도 한 줄이었습니다.
        self.assertEqual(held["G0378L100"]["shares"], 3_060_953 + 173_975)
        self.assertEqual(held["06849F108"]["shares"], 1_642_668 + 139_420)
        # 전체를 다시 적은 정정(브룩필드 2026-11-18)의 금액이 들어갑니다.
        self.assertEqual(held["165167735"]["value"], 460_000_000)
        self.assertEqual(held["G89479102"]["value"], 252_000_000)
        self.assertEqual(held["008073AA6"].get("type"), "PRN")
        self.assertEqual(q["total"], 460_000_000 + 252_000_000 + 303_900_000 + 72_500_000
                         + 12_449_004 + 851_689)
        self.assertEqual((q["lines"], q["unit"]), (8, "usd"))
        self.assertEqual(q["amended_by"], [BK_Q3A])
        self.assertEqual(q["amended_applied"], [{"accession": BK_Q3A, "type": "RESTATEMENT",
                                                 "no": 1, "lines": 8}])
        self.assertNotIn("total_mismatch", q)
        # 13F-NT 는 읽어서 기록하고, 이어 받을 곳이 있으니 알리지 않습니다.
        self.assertEqual(book["notices"], [{
            "period": "2026-09-30", "filed": "2026-11-17", "accession": NT_ACC, "form": "13F-NT",
            "reporters": [{"file_number": "028-14349", "name": "Brookfield Corp"},
                          {"file_number": "028-17598", "name": "Russell Investments Group, Ltd."},
                          {"file_number": "028-17875", "name": "Hartree Partners, LP"}],
            "covered": True}])
        self.assertFalse(self.notice.exists())
        # 처음 저장하는 분기에 딸린 정정이라 '정정 공시가 떴습니다' 알림도 없습니다.
        self.assertFalse(self.alert.exists())
        self.assertEqual(book["manager"]["reported_by"], [{
            "cik": BROOKFIELD, "name": "Brookfield Corp", "file_number": "028-14349",
            "from": "2026-09-30", "managers": list(MANAGERS)}])
        # 직접 낸 2분기가 있으니 브룩필드 2분기는 받지도 않습니다. 원문은 브룩필드 폴더에서.
        self.assertFalse(sec.fetched(BK_Q2))
        self.assertTrue(any(f"/data/{int(BROOKFIELD)}/{digits(BK_Q3)}/" in u for u in sec.asked))
        self.assertFalse(sec.fetched("0001193125-25-000001"))

    def test_a_second_run_changes_nothing(self):
        self.assertEqual(self.run_fetch(FakeSec(self.book))[0], 0)
        saved = self.out.read_bytes()
        sec = FakeSec(self.book)
        code, _, log = self.run_fetch(sec)
        self.assertEqual(code, 0, log)
        self.assertEqual(self.out.read_bytes(), saved)
        # 이미 받은 분기·정정·13F-NT 는 다시 받지 않습니다(평일마다 도는 작업).
        self.assertFalse(any(digits(a) in u for a in (BK_Q3, BK_Q3A, NT_ACC) for u in sec.asked))

    def test_the_cover_totals_check_the_whole_table_not_our_share(self):
        # 표지의 총액·줄 수는 브룩필드 표 전체의 것입니다. 우리 몫과 견주면 늘 '다르다'가 됩니다.
        only = [("13F-HR", "2026-09-30", "2026-11-17", BK_Q3)]
        code, book, log = self.run_fetch(FakeSec(self.book, brookfield=only))
        self.assertEqual(code, 0, log)
        q = book["quarters"][-1]
        for key in ("total_mismatch", "lines_mismatch"):
            self.assertNotIn(key, q)
            self.assertNotIn(key, q["via"])
        # 받다 만 표처럼 표 전체가 표지와 다르면 그것은 남깁니다.
        broken = cover(q3_rows()).replace(b"<tableEntryTotal>11<", b"<tableEntryTotal>12<")
        self.out.write_text(json.dumps(self.book), encoding="utf-8")
        sec = FakeSec(self.book, brookfield=only, docs={digits(BK_Q3): (table(q3_rows()), broken)})
        code, book, log = self.run_fetch(sec)
        self.assertEqual(book["quarters"][-1]["via"]["lines_mismatch"], 12)
        self.assertIn("그 공시의 표가 표지와 다릅니다", log)

    def test_a_cover_without_our_managers_saves_no_quarter(self):
        # 빈 분기를 저장하면 화면이 '전부 팔았다'로 읽습니다. 저장하지 않고 빨간불.
        sec = FakeSec(self.book, docs={digits(BK_Q3): (table(q3_rows()), cover(q3_rows(), ours=False))})
        code, book, log = self.run_fetch(sec)
        self.assertEqual(code, 1)
        self.assertEqual(book["quarters"][-1]["period"], "2026-06-30")
        self.assertIn("우리 몫을 못 찾았습니다", log)

    def test_rows_listed_only_as_reporting_for_brookfield_are_not_ours(self):
        # 브룩필드 2분기 표지는 오크트리를 otherManagersInfo(브룩필드 몫을 대신 신고한 곳)로만
        # 적었습니다. 그 칸을 우리 순번으로 읽으면 안 됩니다.
        rows, seqs = fetch.kept_rows(fetch.rows_of(table(BROOKFIELD_ONLY)),
                                     cover(BROOKFIELD_ONLY, ours=False, period="06-30-2026"), MANAGERS)
        self.assertEqual((rows, seqs), ([], []))

    def test_a_restatement_without_our_rows_is_not_merged(self):
        sec = FakeSec(self.book, docs={digits(BK_Q3A): (
            table(BROOKFIELD_ONLY), cover(BROOKFIELD_ONLY, amend="RESTATEMENT"))})
        code, book, log = self.run_fetch(sec)
        self.assertEqual(code, 1, log)
        q = book["quarters"][-1]
        # 원본 숫자 그대로 — 통째로 지우지 않습니다.
        self.assertEqual({h["cusip"]: h["value"] for h in q["holdings"]}["165167735"], 440_400_000)
        self.assertNotIn("amended_applied", q)
        self.assertIn("우리 몫 줄이 없습니다", log)

    def later_amendment(self, rows):
        """원본만 있던 분기에 며칠 뒤 추가분 정정(NEW HOLDINGS)이 들어오는 경우."""
        first = [("13F-HR", "2026-09-30", "2026-11-17", BK_Q3)]
        self.assertEqual(self.run_fetch(FakeSec(self.book, brookfield=first))[0], 0)
        later = [("13F-HR/A", "2026-09-30", "2026-12-01", BK_Q3A), *first]
        sec = FakeSec(self.book, brookfield=later,
                      docs={digits(BK_Q3A): (table(rows), cover(rows, amend="NEW HOLDINGS"))})
        return self.run_fetch(sec)

    def test_a_brookfield_only_amendment_is_merged_quietly(self):
        code, book, log = self.later_amendment(BROOKFIELD_ONLY)
        self.assertEqual(code, 0, log)
        q = book["quarters"][-1]
        self.assertEqual(q["amended_applied"][0]["lines"], 0)
        self.assertEqual({h["cusip"]: h["value"] for h in q["holdings"]}["165167735"], 440_400_000)
        self.assertFalse(self.alert.exists(), "우리 몫이 없는 브룩필드 정정까지 알렸습니다")

    def test_an_amendment_with_our_rows_is_merged_and_announced(self):
        extra = row("NEW OAKTREE PICK INC", "888888888", 1_000, 50_000, "7")
        code, book, log = self.later_amendment([*BROOKFIELD_ONLY, extra])
        self.assertEqual(code, 0, log)
        held = {h["cusip"]: h for h in book["quarters"][-1]["holdings"]}
        self.assertEqual(held["888888888"]["shares"], 1_000)
        text = self.alert.read_text(encoding="utf-8")
        self.assertIn("Brookfield Corp 가 낸 정정 · 우리 몫 1줄", text)
        self.assertIn(f"/data/{int(BROOKFIELD)}/{digits(BK_Q3A)}/", text)

    def test_an_own_13f_still_wins_over_the_reporter(self):
        own = "0000949509-26-000099"
        mine = [row("EXPAND ENERGY CORP", "165167735", 5_237_477, 440_400_000, "1,2"),
                row("TORM PLC", "G89479102", 6_329_874, 240_900_000, "1,2"),
                row("BARRICK MINING CORP", "06849F108", 1_642_668, 66_830_000, "1,2")]
        sec = FakeSec(self.book, own_extra=[("13F-HR", "2026-09-30", "2026-11-14", own)],
                      docs={digits(own): (table(mine), cover(mine))})
        code, book, log = self.run_fetch(sec)
        self.assertEqual(code, 0, log)
        q = book["quarters"][-1]
        self.assertEqual(q["accession"], own)
        self.assertNotIn("via", q)
        self.assertFalse(sec.fetched(BK_Q3) or sec.fetched(BK_Q3A))

    def test_an_uncovered_13f_nt_is_recorded_and_announced_once(self):
        # 이어 받을 곳을 아직 정하지 않았던 때(2026-11-17 ~ 12-19)의 오크트리.
        code, book, log = self.run_fetch(FakeSec(self.book), reporters=())
        self.assertEqual(code, 0, log)
        self.assertEqual(book["quarters"][-1]["period"], "2026-06-30")
        self.assertFalse(book["notices"][0]["covered"])
        text = self.notice.read_text(encoding="utf-8")
        self.assertIn("13F 대신 13F-NT", text)
        self.assertIn("Brookfield Corp (028-14349)", text)
        self.assertIn(f"/data/{int(OAKTREE)}/{digits(NT_ACC)}/", text)
        self.notice.unlink()
        saved = self.out.read_bytes()
        code, _, _ = self.run_fetch(FakeSec(self.book), reporters=())
        self.assertEqual(code, 0)
        self.assertFalse(self.notice.exists(), "같은 13F-NT 를 두 번 알렸습니다")
        self.assertEqual(self.out.read_bytes(), saved)

    def test_an_old_13f_nt_is_recorded_but_does_not_alert(self):
        # 13F-NT 를 처음 읽는 날, 이미 뒤 분기를 가진 옛 13F-NT 는 화면을 멈추게 하지
        # 않습니다. 기록만 하고(다시 받지 않게) 알리지 않습니다.
        old_acc = "0000949509-18-000001"
        old_cover = NT_COVER.replace("09-30-2026", "03-31-2018").encode()
        sec = FakeSec(self.book, own_extra=[("13F-NT", "2018-03-31", "2018-05-15", old_acc)],
                      nt_extra={old_acc: old_cover})
        code, book, log = self.run_fetch(sec)
        self.assertEqual(code, 0, log)
        self.assertEqual({n["accession"] for n in book["notices"]}, {NT_ACC, old_acc})
        self.assertFalse(self.notice.exists(), "옛 13F-NT 를 알렸습니다")
        self.assertIn("옛 분기 13F-NT 1건", log)
        # 이어 받을 곳이 없는 새 13F-NT 와 함께 와도 알림에는 새 것만 들어갑니다.
        self.out.write_text(json.dumps(self.book), encoding="utf-8")
        sec = FakeSec(self.book, own_extra=[("13F-NT", "2018-03-31", "2018-05-15", old_acc)],
                      nt_extra={old_acc: old_cover})
        code, book, log = self.run_fetch(sec, reporters=())
        self.assertEqual(code, 0, log)
        text = self.notice.read_text(encoding="utf-8")
        self.assertIn(digits(NT_ACC), text)
        self.assertNotIn(digits(old_acc), text)

    def test_an_unreadable_13f_nt_is_retried_and_fails_the_run(self):
        code, book, log = self.run_fetch(FakeSec(self.book, nt_cover=b""))
        self.assertEqual(code, 1, log)
        self.assertNotIn("notices", book)


class SubmissionPagesTests(unittest.TestCase):
    def test_old_reporter_pages_are_skipped_but_unknown_ones_are_read(self):
        recent = {"form": [], "reportDate": [], "filingDate": [], "accessionNumber": []}
        body = json.dumps({"filings": {"recent": recent, "files": [
            {"name": "CIK0001001085-submissions-001.json", "filingFrom": "2024-01-02",
             "filingTo": "2026-09-29"},
            {"name": "CIK0001001085-submissions-002.json", "filingFrom": "2026-09-30",
             "filingTo": "2026-12-01"},
            {"name": "CIK0001001085-submissions-003.json"}]}}).encode()
        asked = []

        def get(url, contact, tries=3):
            asked.append(url.rsplit("/", 1)[-1])
            return body if url.endswith(f"CIK{BROOKFIELD}.json") else json.dumps(recent).encode()

        with patch.object(fetch, "get", side_effect=get):
            blocks = fetch.submission_blocks(BROOKFIELD, "fixture-only", filed_after="2026-09-30")
            self.assertEqual(len(blocks), 3)
            self.assertNotIn("CIK0001001085-submissions-001.json", asked)
            self.assertIn("CIK0001001085-submissions-002.json", asked)
            self.assertIn("CIK0001001085-submissions-003.json", asked)
            asked.clear()
            self.assertEqual(len(fetch.submission_blocks(BROOKFIELD, "fixture-only")), 4)
            self.assertIn("CIK0001001085-submissions-001.json", asked)


class CoverParserTests(unittest.TestCase):
    """원문 그대로의 조각으로 표지·표 읽기를 고정합니다."""

    def test_the_13f_nt_names_who_reports_for_oaktree(self):
        nt = NT_COVER.encode()
        self.assertEqual(fetch.own_file_number(nt), "028-05050")
        self.assertEqual(fetch.reporting_managers(nt), [
            {"file_number": "028-14349", "name": "Brookfield Corp"},
            {"file_number": "028-17598", "name": "Russell Investments Group, Ltd."},
            {"file_number": "028-17875", "name": "Hartree Partners, LP"}])
        self.assertEqual(fetch.included_managers(nt), {})

    def test_sequence_numbers_map_to_file_numbers_and_rows(self):
        c = cover(q3_rows())
        inc = fetch.included_managers(c)
        self.assertEqual((inc["7"]["file_number"], inc["8"]["file_number"]), MANAGERS)
        self.assertEqual(inc["7"]["name"], "Oaktree Capital Management, L.P.")
        # 같은 표지의 otherManagersInfo(오크트리가 브룩필드 몫을 대신 신고)는 순번 목록과 다릅니다.
        self.assertEqual([m["file_number"] for m in fetch.reporting_managers(c)], list(MANAGERS))
        rows = fetch.rows_of(table([ROW_AEROVIRONMENT, ROW_ALVOTECH, *BROOKFIELD_ONLY]))
        self.assertEqual([r["manager"] for r in rows], ["7", "8", "", "1", "4"])
        self.assertEqual((rows[0]["type"], rows[0]["shares"], rows[0]["value"]), ("PRN", 14031000, 12449004))
        kept, seqs = fetch.kept_rows(rows, c, MANAGERS)
        self.assertEqual(seqs, ["7", "8"])
        self.assertEqual([r["name"] for r in kept], ["AEROVIRONMENT INC", "ALVOTECH SA"])
        # 우리 파일번호 하나만 주면 그 순번만.
        self.assertEqual([r["name"] for r in fetch.kept_rows(rows, c, ["028-21340"])[0]], ["ALVOTECH SA"])

    def test_tags_and_file_numbers_are_compared_as_numbers(self):
        self.assertEqual(fetch.seq_tags("1,2"), {"1", "2"})
        self.assertEqual(fetch.seq_tags(" 07 "), {"7"})
        self.assertEqual(fetch.seq_tags(""), set())
        self.assertEqual(fetch.file_key("028-05050"), fetch.file_key("28-5050"))
        self.assertNotEqual(fetch.file_key("028-05050"), fetch.file_key("028-21340"))
        # 직접 낸 시절의 줄처럼 "1,2" 가 붙어도 하나만 맞으면 우리 몫입니다.
        mixed = [{"manager": "5,7"}, {"manager": "5"}]
        self.assertEqual(fetch.kept_rows(mixed, cover(q3_rows()), MANAGERS)[0], [{"manager": "5,7"}])


class ReportedByRegistryTests(unittest.TestCase):
    BASE = {"slug": "sample", "cik": "0000000003", "filing_name": "Sample LP",
            "name": {"en": "Sample", "ko": "샘플"}, "since": 2013}
    GOOD = {"cik": "0000000009", "filing_name": "Parent Corp", "file_number": "028-14349",
            "from": "2026-09-30", "managers": ["028-05050", "028-21340"]}

    def load_one(self, reported):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "investors.json"
            path.write_text(json.dumps({"investors": [{**self.BASE, "reported_by": reported}]}),
                            encoding="utf-8")
            return load(path)[0]

    def test_the_real_registry_follows_brookfield_for_oaktree(self):
        rep = one("oaktree").reported_by
        self.assertEqual(rep, (Reporter(BROOKFIELD, "Brookfield Corp", "028-14349", "2026-09-30", MANAGERS),))
        self.assertIsNone(one("oaktree").reporter_for("2026-06-30"))
        self.assertEqual(one("oaktree").reporter_for("2027-03-31").cik, BROOKFIELD)
        # 다른 투자자는 대신 내는 곳이 없습니다.
        self.assertEqual([i.slug for i in load() if i.reported_by], ["oaktree"])

    def test_a_valid_reporter_is_read(self):
        inv = self.load_one([self.GOOD])
        self.assertEqual(inv.reported_by[0].managers, ("028-05050", "028-21340"))
        self.assertEqual(inv.reported_by[0].start, "2026-09-30")

    def test_bad_reporters_are_rejected(self):
        bad = [
            {**self.GOOD, "cik": "0000000003"},            # 자기 번호
            {**self.GOOD, "cik": "9"},                     # 열 자리 아님
            {**self.GOOD, "filing_name": ""},
            {**self.GOOD, "file_number": "14349"},
            {**self.GOOD, "from": "2026-09-29"},           # 분기말이 아님
            {**self.GOOD, "from": "2010-09-30"},           # since 보다 앞
            {**self.GOOD, "managers": []},
            {**self.GOOD, "managers": ["028-05050", "028-05050"]},
            {**self.GOOD, "managers": "028-05050"},
        ]
        for entry in bad:
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.load_one([entry])
        with self.assertRaises(ValueError):                 # 시작 분기가 거꾸로
            self.load_one([{**self.GOOD, "from": "2027-03-31"}, self.GOOD])


class ReportedByWatcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = Path(self.tmp.name) / "oaktree.json"
        self.investor = SimpleNamespace(slug="oaktree", cik=OAKTREE, since=2013, output=self.output,
                                        reported_by=(REPORTER,))
        self.own = [{"form": "13F-NT", "period": "2026-09-30", "filed": "2026-11-17", "accession": NT_ACC},
                    {"form": "13F-HR", "period": "2026-06-30", "filed": "2026-08-14",
                     "accession": "0000949509-26-000005"}]
        self.brookfield = [
            {"form": "13F-HR/A", "period": "2026-09-30", "filed": "2026-11-18", "accession": BK_Q3A},
            {"form": "13F-HR", "period": "2026-09-30", "filed": "2026-11-17", "accession": BK_Q3},
            {"form": "13F-HR", "period": "2026-06-30", "filed": "2026-08-14", "accession": BK_Q2},
            {"form": "13F-HR/A", "period": "2025-03-31", "filed": "2025-08-14", "accession": "old-fix"}]

    def write(self, quarters, notices=()):
        self.output.write_text(json.dumps({"quarters": quarters, "notices": list(notices)}), encoding="utf-8")

    def test_the_13f_nt_and_brookfield_filings_are_new_until_recorded(self):
        self.write([{"accession": "0000949509-26-000005"}])
        new = watch.changed(self.investor, self.own, [(REPORTER, self.brookfield)])
        # 브룩필드 자기 옛 분기의 정정과, 직접 낸 2분기와 같은 분기의 브룩필드 공시는 보지 않습니다.
        self.assertEqual({r["accession"] for r in new}, {NT_ACC, BK_Q3, BK_Q3A})
        self.write([{"accession": "0000949509-26-000005"},
                    {"accession": BK_Q3, "amended_by": [BK_Q3A]}], [{"accession": NT_ACC}])
        self.assertEqual(watch.changed(self.investor, self.own, [(REPORTER, self.brookfield)]), [])

    def test_a_quarter_we_filed_ourselves_ignores_the_reporter(self):
        self.write([{"accession": "0000949509-26-000005"}, {"accession": "own-q3"}], [{"accession": NT_ACC}])
        own = [*self.own, {"form": "13F-HR", "period": "2026-09-30", "filed": "2026-11-14",
                           "accession": "own-q3"}]
        self.assertEqual(watch.changed(self.investor, own, [(REPORTER, self.brookfield)]), [])

    def test_main_asks_for_13f_nt_and_the_reporter_list(self):
        self.write([{"accession": "0000949509-26-000005"},
                    {"accession": BK_Q3, "amended_by": [BK_Q3A]}], [{"accession": NT_ACC}])
        calls = []

        def fake_recent(cik, contact, getter=None, forms=("13F-HR", "13F-HR/A")):
            calls.append((cik, forms))
            return self.own if cik == OAKTREE else self.brookfield

        with patch.dict(os.environ, {"SEC_CONTACT": "fixture-only"}), \
                patch.object(watch, "ALERT", Path(self.tmp.name) / "a.txt"), \
                patch.object(watch, "NOTICE_ALERT", Path(self.tmp.name) / "n.txt"), \
                patch.object(watch, "load", return_value=[self.investor]), \
                patch.object(watch, "recent_filings", side_effect=fake_recent), \
                patch.object(watch.fetch_13f, "main", return_value=0) as collect, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(watch.main([]), 0)
        collect.assert_not_called()
        self.assertIn("13F-NT", calls[0][1])
        self.assertEqual(calls[1][0], BROOKFIELD)


if __name__ == "__main__":
    unittest.main()
