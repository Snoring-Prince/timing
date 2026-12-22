#!/usr/bin/env python3
"""Lightweight watcher: run the full collector only for changed investors."""
import argparse
import json
import os
from pathlib import Path

import fetch_13f
from titans.registry import load
from titans.sec import recent_filings

ALERT = Path("amend-alert.txt")
NOTICE_ALERT = Path(fetch_13f.NOTICE_ALERT)
# 우리 번호는 13F-NT 도 봅니다 — 직접 내던 투자자가 다른 운용사에 신고를 맡기면
# 그 분기는 13F-HR 목록에서 조용히 사라집니다(오크트리 2026년 3분기).
OWN_FORMS = ("13F-HR", "13F-HR/A", *fetch_13f.NOTICE_FORMS)


def known_accessions(path):
    if not Path(path).exists():
        return set()
    book = json.loads(Path(path).read_text(encoding="utf-8"))
    known = {q["accession"] for q in book.get("quarters", []) if q.get("accession")}
    known.update(a for q in book.get("quarters", []) for a in q.get("amended_by", []))
    # 둘 다 영영 다시 받을 일이 없는 알려진 상태입니다. 여기서 모르면 새 공시가
    # 없는 날에도 그 투자자의 전체 수집을 매번 다시 겁니다(오크트리 2013-03-31 정정).
    known.update(f["accession"] for f in book.get("skipped_filings", [])
                 if f.get("reason") in ("pre-xml", "original-pre-xml"))
    # 수집기가 읽어 기록해 둔 13F-NT.
    known.update(n["accession"] for n in book.get("notices", []) if n.get("accession"))
    return known


def reporter_for(investor, period):
    """그 분기를 대신 내는 운용사 설정(없으면 None)."""
    found = None
    for rep in getattr(investor, "reported_by", ()) or ():
        if rep.start <= period:
            found = rep
    return found


def changed(investor, rows, reported=()):
    """새 접수번호 — 우리 번호의 13F·정정·13F-NT, 그리고 대신 내는 운용사의 13F·정정.

    대신 내는 운용사의 공시는 **그 운용사가 맡은 분기 중 우리 번호가 직접 13F-HR 을
    내지 않은 분기**만 봅니다. 브룩필드는 자기 옛 분기 정정도 자주 내는데, 그것까지
    새 것으로 세면 평일마다 오크트리 전체 수집을 헛되이 겁니다."""
    known = known_accessions(investor.output)
    since = f"{investor.since}-01-01"
    new = [row for row in rows if row["period"] >= since and row["accession"] not in known]
    ours = {row["period"] for row in rows if row.get("form") == "13F-HR"}
    for rep, rep_rows in reported:
        for row in rep_rows:
            if (row.get("form") in ("13F-HR", "13F-HR/A") and row["period"] >= since
                    and reporter_for(investor, row["period"]) is rep
                    and row["period"] not in ours and row["accession"] not in known):
                new.append(row)
    return new


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-all", action="store_true",
                        help="run every collector even when no new accession is visible")
    args = parser.parse_args(argv)
    contact = os.environ.get("SEC_CONTACT", "").strip()
    if not contact:
        print("받을 수 없습니다: 비밀값 SEC_CONTACT 가 없습니다.")
        return 1
    ALERT.unlink(missing_ok=True)
    NOTICE_ALERT.unlink(missing_ok=True)
    selected, errors = [], []
    for investor in load():
        try:
            rows = recent_filings(investor.cik, contact, forms=OWN_FORMS)
            reported = [(rep, recent_filings(rep.cik, contact))
                        for rep in getattr(investor, "reported_by", ()) or ()]
            new = changed(investor, rows, reported)
            extra = "".join(f" · 대신 내는 {rep.filing_name} {len(r)}건" for rep, r in reported)
            print(f"{investor.slug}: 최신 목록 {len(rows)}건{extra} · 새 접수 {len(new)}건")
            if args.verify_all or new:
                selected.append(investor)
                for row in new:
                    print(f"  {row['form']} {row['period']} {row['accession']}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{investor.slug}: 공시 감시 실패: {exc}")
    for investor in selected:
        try:
            if fetch_13f.main(investor.slug):
                errors.append(f"{investor.slug}: 공시 수집 실패")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{investor.slug}: 공시 수집 중 예외: {exc}")
    if not selected:
        print("새 공시 없음: 무거운 원문 수집을 실행하지 않습니다.")
    if errors:
        print("\n".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
