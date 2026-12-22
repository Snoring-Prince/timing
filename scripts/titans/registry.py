"""Load and validate the one investor registry used by collectors and pages."""
from dataclasses import dataclass
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data/titans/investors.json"

FILE_NUMBER = re.compile(r"\d{2,3}-\d{4,6}")
QUARTER_END = re.compile(r"\d{4}-(?:03-31|06-30|09-30|12-31)")


@dataclass(frozen=True)
class Reporter:
    """투자자 대신 13F 를 내는 다른 운용사(오크트리 → 브룩필드, 2026년 3분기부터).

    `start` 분기부터 그 투자자가 자기 번호로 13F-HR 을 내지 않은 분기는 이 운용사의
    13F 에서 `managers` 파일번호가 붙은 줄만 골라 씁니다(CLAUDE.md 9-3 오크트리)."""
    cik: str
    filing_name: str
    file_number: str    # 대신 낸 운용사 자신의 13F 파일번호 — 13F-NT 가 이 번호를 적습니다
    start: str          # 대신 내기 시작한 분기말(investors.json 의 "from")
    managers: tuple     # 그 공시에서 우리 투자자 몫에 붙는 파일번호들


@dataclass(frozen=True)
class Investor:
    slug: str
    cik: str
    filing_name: str
    name: dict
    since: int
    active: bool = True
    # 같은 포트폴리오를 예전에 다른 CIK 로 내던 법인 — ((CIK, 공시 법인명), ...).
    # 공시를 멈춘 번호라 수집기가 한 번에 이어 붙이고, 감시기는 지금 번호만 봅니다
    # (테퍼 — CLAUDE.md 9-3).
    predecessors: tuple = ()
    # 예전 번호 중 **같은 분기를 지금 번호와 둘 다 낸** 것을 합칠 번호들.
    # 기본은 "겹치면 지금 번호가 이긴다"(테퍼). 애크먼은 지주회사(지금 번호)가
    # 2025~2026년 1분기에 자기 몫 하워드 휴즈만 따로 냈고 펀드 몫은 예전 번호가
    # 냈다 — 서로 다른 주머니라 더해야 한다(정찰 6차, CLAUDE.md 9-3).
    merge_overlap: tuple = ()
    # 대신 13F 를 내는 운용사들(Reporter) — 시작 분기 순서.
    reported_by: tuple = ()

    @property
    def output(self):
        return ROOT / f"data/titans/{self.slug}.json"

    def reporter_for(self, period):
        """그 분기를 대신 내는 운용사(없으면 None) — 시작 분기가 그 분기 이하인 마지막 것."""
        found = None
        for rep in self.reported_by or ():
            if rep.start <= period:
                found = rep
        return found


def _reporters(row, inv, own_ciks):
    """investors.json 의 reported_by 를 검사해 Reporter 튜플로 바꿉니다."""
    out = []
    for o in row.get("reported_by") or ():
        cik = str(o.get("cik") or "")
        name = str(o.get("filing_name") or "")
        number = str(o.get("file_number") or "")
        start = str(o.get("from") or "")
        managers = o.get("managers")
        if not re.fullmatch(r"\d{10}", cik) or cik in own_ciks or not name:
            raise ValueError(f"{inv.slug}: invalid reporter {cik!r}")
        if not FILE_NUMBER.fullmatch(number):
            raise ValueError(f"{inv.slug}: reporter file number must look like 028-12345")
        if not QUARTER_END.fullmatch(start) or int(start[:4]) < inv.since:
            raise ValueError(f"{inv.slug}: reporter 'from' must be a quarter end after since")
        if (not isinstance(managers, list) or not managers
                or len(set(managers)) != len(managers)
                or not all(isinstance(m, str) and FILE_NUMBER.fullmatch(m) for m in managers)):
            raise ValueError(f"{inv.slug}: reporter managers must be distinct file numbers")
        out.append(Reporter(cik, name, number, start, tuple(managers)))
    if [r.start for r in out] != sorted({r.start for r in out}):
        raise ValueError(f"{inv.slug}: reporters must start in distinct, increasing quarters")
    return tuple(out)


def load(path=REGISTRY):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    investors = []
    seen_slugs = set()
    seen_ciks = set()
    for row in raw.get("investors", []):
        inv = Investor(**row)
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", inv.slug):
            raise ValueError(f"invalid investor slug: {inv.slug!r}")
        if not re.fullmatch(r"\d{10}", inv.cik):
            raise ValueError(f"{inv.slug}: CIK must have ten digits")
        if (inv.slug in seen_slugs or inv.cik in seen_ciks or not inv.filing_name
                or not all(inv.name.get(k) for k in ("en", "ko"))):
            raise ValueError(f"invalid or duplicate investor: {inv.slug}")
        # (CIK, 공시 법인명) 짝의 튜플로 둡니다.
        pairs = tuple((str(o.get("cik") or ""), str(o.get("filing_name") or ""))
                      for o in (row.get("predecessors") or ()))
        for ocik, oname in pairs:
            if not re.fullmatch(r"\d{10}", ocik) or ocik == inv.cik or ocik in seen_ciks or not oname:
                raise ValueError(f"{inv.slug}: invalid predecessor {ocik!r}")
            seen_ciks.add(ocik)
        merge = tuple(str(o.get("cik")) for o in (row.get("predecessors") or ())
                      if o.get("merge") is True)
        for o in (row.get("predecessors") or ()):
            if "merge" in o and not isinstance(o["merge"], bool):
                raise ValueError(f"{inv.slug}: predecessor merge must be true/false")
        inv = Investor(**{**row, "predecessors": pairs, "merge_overlap": merge,
                          "reported_by": ()})
        if not 1994 <= inv.since <= 2100:
            raise ValueError(f"{inv.slug}: invalid first year")
        # 대신 낸 곳은 다른 투자자 것이 아니라 공시를 빌려 오는 곳이라 seen_ciks 에 넣지 않습니다.
        inv = Investor(**{**row, "predecessors": pairs, "merge_overlap": merge,
                          "reported_by": _reporters(row, inv, {inv.cik, *(c for c, _ in pairs)})})
        seen_slugs.add(inv.slug)
        seen_ciks.add(inv.cik)
        if inv.active:
            investors.append(inv)
    if not investors:
        raise ValueError("investor registry is empty")
    return investors


def one(slug, path=REGISTRY):
    for inv in load(path):
        if inv.slug == slug:
            return inv
    raise ValueError(f"unknown investor: {slug}")


# Warrants and rights are reported as SH rows under the issuer's own CUSIP prefix,
# so without this they were added to the common stock's shares and value (Oaktree
# 2026Q2: Alvotech warrants were 75% of the "ALVO" row). The pattern matches the 13F
# class strings actually seen — WARRANT, *W EXP mm/dd/yy, W EXP, EQUITY WRT, RIGHT —
# and nothing else in any saved book (2026-11-23). Units and trust units stay shares.
# Keep this identical to isShare() in titans/shared/investor.js and overview.js.
NON_SHARE = re.compile(r"\bWARRANTS?\b|\bWRTS?\b|\bWTS?\b|\bW EXP\b|\bRIGHTS?\b|\bRTS?\b")


def is_share(holding):
    """Options name underlying shares; PRN names principal, not share counts;
    warrants and rights are not the company's shares either."""
    return (str(holding.get("type") or "SH").strip().upper() == "SH"
            and not str(holding.get("putCall") or "").strip()
            and not NON_SHARE.search(str(holding.get("class") or "").upper()))


def books(investors=None, *, strict=False):
    """Read active books; destructive cache pruning requires a complete set."""
    result = []
    for investor in investors if investors is not None else load():
        if not investor.output.exists():
            if strict:
                raise ValueError(f"missing investor book: {investor.output}")
            continue
        book = json.loads(investor.output.read_text(encoding="utf-8"))
        saved_raw = str((book.get("manager") or {}).get("cik") or "")
        saved_cik = saved_raw.zfill(10) if saved_raw else ""
        if saved_cik and hasattr(investor, "cik") and saved_cik != investor.cik:
            raise ValueError(f"{investor.slug}: saved book belongs to CIK {saved_cik}")
        if book.get("quarters"):
            result.append(book)
        elif strict:
            raise ValueError(f"empty investor book: {investor.output}")
    return result
