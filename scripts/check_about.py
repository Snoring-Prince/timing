#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""설명 글(.about)에 박힌 숫자가 아직 맞는지 대조합니다.

왜 필요한가
-----------
`timing/index.html` 의 `.about` 문단은 **HTML 에 직접 박혀 있어야 합니다.** 사전(D)으로
옮기면 JS 가 그리게 되고, JS 를 안 돌리는 크롤러가 받는 페이지는 다시 빈 페이지가
됩니다(CLAUDE.md 6-2). 그래서 글 속 숫자도 손으로 적혀 있는데, `backtest.json` 은
주 1회 다시 계산됩니다. **아무도 확인하지 않으면 글의 숫자만 조용히 낡습니다.**

두 가지를 봅니다
----------------
1. 숫자가 맞는가      — 적힌 값과 다시 계산한 값의 차이
2. 문장의 논지가 사는가 — "평균이 중앙값보다 훨씬 크다", "공포가 셀수록 승률이 높다"

숫자는 조금씩 늘 움직입니다(표본이 매주 늘어남). 그래서 자릿수가 하나 바뀌었다고
매주 실패하면 아무도 안 봅니다. **글이 틀려 보일 만큼 벌어졌을 때만** 실패합니다.

  경고  적힌 자릿수와 다름 — 알려만 주고 넘어감
  오류  글이 오해를 부를 만큼 벌어짐 / 논지가 깨짐 — 종료코드 1

한국어와 영어 문단이 서로 다른 숫자를 말하는 경우도 오류입니다(한쪽만 고친 것).

봇이 매주 고쳐 씁니다 (2026-11-29)
---------------------------------
`--write` 를 주면 숫자를 새 값으로 **두 언어 같이** 고쳐 쓴 뒤 대조합니다. 주간 백테스트
작업이 이렇게 돌려서, 표본이 매주 늘어 생기는 자릿수 차이는 사람이 고칠 일이 없습니다.
바꾸는 것은 정규식이 가리키는 숫자 글자뿐이고 문장·태그·줄바꿈은 한 글자도 안 건드립니다.

**하나라도 막히면 아무것도 안 고칩니다.** 논지가 깨졌거나, 숫자가 한 번에 허용 범위보다
크게 움직였거나(위의 '오류'와 같은 문턱), 숫자가 든 문장을 못 찾으면 그대로 두고
종료코드 1 — 그때는 사람이 문단을 다시 봐야 합니다. 일부만 고치면 한 문단 안에서
이번 주 숫자와 지난주 숫자가 섞입니다.

    python scripts/check_about.py            대조만 (PR 검사)
    python scripts/check_about.py --write    고쳐 쓴 뒤 대조 (주간 작업)
"""
import argparse
import json
import os
import pathlib
import re
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = ROOT / "timing" / "index.html"
BT = ROOT / "data" / "backtest.json"

OK, WARN, ERR = "✓", "경고", "오류"


# ── 글에서 숫자 꺼내기 ────────────────────────────────────────────────
def flatten(raw: str, base: int = 0):
    """문단을 태그 없는 한 줄로 편다. 펴낸 글자마다 원래 HTML 의 자리를 같이 돌려준다 —
    대조는 펴낸 글로 하고, 고쳐 쓰기는 그 자리를 따라가 원문의 숫자 글자만 바꾼다.

    펴는 순서는 예전 prose() 그대로다: 태그 지우기 → &amp; → &nbsp; → 공백 뭉치기 → 양끝.
    한 단계씩 같은 정규식으로 하므로 펴낸 글이 예전과 글자까지 같다(test_about.py 가 대조)."""
    chars, where = list(raw), list(range(base, base + len(raw)))

    def swap(pattern, repl):
        nonlocal chars, where
        text = "".join(chars)
        out_c, out_w, last = [], [], 0
        for m in re.finditer(pattern, text):
            out_c += chars[last:m.start()]
            out_w += where[last:m.start()]
            if repl:
                out_c.append(repl)
                out_w.append(where[m.start()])
            last = m.end()
        chars, where = out_c + chars[last:], out_w + where[last:]

    swap(r"<[^>]+>", "")
    swap(re.escape("&amp;"), "&")
    swap(re.escape("&nbsp;"), " ")
    swap(r"\s+", " ")
    text = "".join(chars)
    lead = len(text) - len(text.lstrip())
    keep = len(text.rstrip())
    return text[lead:keep], where[lead:keep]


def blocks(html: str) -> dict:
    """.about 의 한국어·영어 문단 — {언어: (펴낸 글, 글자마다 원래 자리)}."""
    i = html.index('<section class="panel about">')
    about = html[i : html.index("</section>", i)]
    out = {}
    for lang in ("ko", "en"):
        m = re.search(r'<div class="prose" data-lang="%s">([\s\S]*?)\n    </div>' % lang, about)
        if not m:
            sys.exit(f"{ERR}: .about 의 {lang} 문단을 못 찾았습니다. 구조가 바뀌었나요?")
        out[lang] = flatten(m.group(1), i + m.start(1))
    return out


def prose(html: str) -> dict:
    """.about 의 한국어·영어 문단을 태그 없는 한 줄로."""
    return {lang: text for lang, (text, _) in blocks(html).items()}


def grab(text: str, pattern: str, label: str, lang: str):
    """문단에서 숫자 하나를 꺼낸다. 못 찾으면 그 자리에서 멈춘다 —
    조용히 건너뛰면 검사가 통과한 것처럼 보인다."""
    m = re.search(pattern, text)
    if not m:
        sys.exit(f"{ERR}: {lang} 문단에서 '{label}' 을 못 찾았습니다.\n"
                 f"       글을 고쳤다면 이 스크립트의 정규식도 같이 고쳐 주세요.\n"
                 f"       찾던 것: {pattern}")
    return float(m.group(1).replace(",", ""))


# ── 대조 항목 ────────────────────────────────────────────────────────
def build(bt: dict) -> list:
    spx = bt["indices"]["spx"]["curve"]
    fng, vix = spx["fng"], spx["vix"]
    y = fng["h"]["1Y"]
    win = {a["key"]: a for a in bt["axes"]}

    # (이름, 한국어 정규식, 영어 정규식, 실제값, 오차허용, 소수자리)
    return [
        ("표본 일수(공포탐욕 0 근처·1년)",
         r"있던 ([\d,]+)일을 보면", r"Across the ([\d,]+) days when",
         y["n"][0], max(3, y["n"][0] * 0.02), 0),
        ("평균 수익률",
         r"평균 수익률은 \+([\d.]+)%", r"mean return was \+([\d.]+)%",
         y["avg"][0], 1.0, 2),
        ("중앙값",
         r"중앙값은 \+([\d.]+)%", r"the median \+([\d.]+)%",
         y["med"][0], 1.0, 2),
        ("평균을 줄인 말",
         r"사면 (\d+)% 번다", r'make (\d+)%',
         round(y["avg"][0]), 1, 0),
        ("중앙값을 줄인 말",
         r"절반이 (\d+)% 아래", r"came in under (\d+)%",
         int(y["med"][0]), 1, 0),
        ("승률(지수 5)",
         r"비율이 (\d+)% 인데", r"a positive return a year later (\d+)% of the time",
         y["win"][5], 3, 0),
        ("승률(지수 24)",
         r"24 는 (\d+)%", r"in the same bucket, it was (\d+)%",
         y["win"][24], 3, 0),
        ("창 크기(±N)",
         r"그 값 ±(\d+) 인 날들", r"within ±(\d+) of it",
         win["fng"]["window"], 0, 0),
        ("표본 문턱(N일)",
         r"표본이 (\d+)일도 안 되는", r"fewer than (\d+) days",
         bt["min_n"], 0, 0),
        ("공포탐욕 전체 일수",
         r"3일부터 ([\d,]+)일입니다", r"covers ([\d,]+) days from 3 January 2011",
         fng["days"], max(3, fng["days"] * 0.01), 0),
        ("VIX+SPY 전체 일수",
         r"29일부터 ([\d,]+)일이라", r"it covers ([\d,]+) days from 29 January 1993",
         vix["days"], max(3, vix["days"] * 0.01), 0),
    ]


def claims(bt: dict) -> list:
    """문장이 주장하는 관계. 숫자가 조금 움직이는 것보다 이쪽이 중요하다 —
    이 관계가 깨지면 문단을 통째로 다시 써야 한다."""
    y = bt["indices"]["spx"]["curve"]["fng"]["h"]["1Y"]
    return [
        ("평균이 중앙값보다 훨씬 크다 (그래서 중앙값으로 긋는다)",
         y["avg"][0] > y["med"][0] * 1.5,
         f"평균 {y['avg'][0]:.2f}% · 중앙값 {y['med'][0]:.2f}%"),
        ("같은 '극단적 공포' 칸 안에서도 승률이 크게 갈린다",
         y["win"][5] - y["win"][24] >= 8,
         f"지수 5 → {y['win'][5]:.0f}% · 지수 24 → {y['win'][24]:.0f}% "
         f"(차이 {y['win'][5]-y['win'][24]:.0f}%p)"),
        ("VIX 표본이 공포탐욕보다 두 배 넘게 길다 (VIX 를 넣은 이유)",
         bt["indices"]["spx"]["curve"]["vix"]["days"]
         > bt["indices"]["spx"]["curve"]["fng"]["days"] * 2,
         f"VIX {bt['indices']['spx']['curve']['vix']['days']:,}일 · "
         f"공포탐욕 {bt['indices']['spx']['curve']['fng']['days']:,}일"),
    ]


def report(html: str, bt: dict) -> int:
    """대조표를 찍고 종료코드를 돌려준다 — 경고는 0, 오류는 1."""
    txt = prose(html)
    warn = err = 0

    print(f"설명 글의 숫자 대조  (backtest.json 갱신 {bt['updated'][:10]})\n")
    print(f"  {'항목':32s} {'글(한)':>9s} {'글(영)':>9s} {'실제':>9s}  판정")
    print("  " + "─" * 72)

    for name, rk, re_, actual, tol, dp in build(bt):
        ko = grab(txt["ko"], rk, name, "한국어")
        en = grab(txt["en"], re_, name, "영어")
        f = lambda v: f"{v:,.{dp}f}"
        if abs(ko - en) > 1e-9:
            mark, note = ERR, "두 언어가 다름"
            err += 1
        elif abs(ko - actual) > tol:
            mark, note = ERR, f"{abs(ko-actual):,.{dp}f} 벌어짐"
            err += 1
        elif abs(ko - round(actual, dp)) > 1e-9:
            mark, note = WARN, f"{abs(ko-actual):,.{max(dp,2)}f} 차이(허용 안)"
            warn += 1
        else:
            mark, note = OK, ""
        print(f"  {name:32s} {f(ko):>9s} {f(en):>9s} {f(actual):>9s}  {mark} {note}")

    print("\n  문장이 주장하는 것")
    for name, held, detail in claims(bt):
        if not held:
            err += 1
        print(f"    {OK if held else ERR} {name}")
        print(f"       {detail}")

    print()
    if err:
        print(f"오류 {err}건 — 설명 글을 고쳐야 합니다.")
        print("  `.about` 문단은 사전이 아니라 timing/index.html 에 직접 박혀 있습니다.")
        print("  두 언어를 같이 고치세요. 논지가 깨졌다면 문단을 다시 쓰세요.")
        return 1
    if warn:
        print(f"경고 {warn}건 — 아직 오해를 부를 정도는 아니지만 자릿수가 어긋났습니다.")
        return 0
    print("전부 맞습니다.")
    return 0


# ── 고쳐 쓰기 (--write) ──────────────────────────────────────────────
LANG = {"ko": "한국어", "en": "영어"}


def written(actual, dp: int) -> str:
    """글에 적을 모양 — 대조가 '맞음'으로 보는 바로 그 값(round(actual, dp))."""
    return f"{round(actual, dp):,.{dp}f}"


def plan(html: str, bt: dict):
    """고칠 자리 (원문 시작, 끝, 새 글자) 와 고칠 내용, 그리고 막힌 이유.

    막힌 이유가 하나라도 있으면 아무것도 고치지 않는다. 문턱은 대조의 '오류'와 같다 —
    허용 범위 안의 움직임은 표본이 늘어난 것이고, 그보다 크면 문단을 사람이 봐야 한다."""
    texts = blocks(html)
    edits, changes, problems = [], [], []
    for name, rk, re_, actual, tol, dp in build(bt):
        want = written(actual, dp)
        for lang, pattern in (("ko", rk), ("en", re_)):
            text, where = texts[lang]
            m = re.search(pattern, text)
            if not m:
                problems.append(f"{LANG[lang]} 문단에서 '{name}' 을 못 찾았습니다 — "
                                f"글을 고쳤다면 이 스크립트의 정규식도 같이 고쳐 주세요.")
                continue
            have = m.group(1)
            if abs(float(have.replace(",", "")) - actual) > tol:
                problems.append(f"{name}({LANG[lang]}) 글 {have} · 새 값 {want} — "
                                f"한 번에 허용({tol:,.2f})보다 크게 움직였습니다.")
                continue
            start, end = where[m.start(1)], where[m.end(1) - 1] + 1
            if html[start:end] != have:
                problems.append(f"{name}({LANG[lang]}) 숫자가 원문에서 한 덩어리가 아닙니다"
                                f"(태그나 줄바꿈이 끼어 있음) — 손으로 고쳐 주세요.")
                continue
            if have != want:
                edits.append((start, end, want))
                changes.append((name, lang, have, want))
    for name, held, detail in claims(bt):
        if not held:
            problems.append(f"논지가 깨졌습니다: {name} ({detail}) — 문단을 다시 써야 합니다.")
    spans = sorted(edits)
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        problems.append("고칠 자리가 서로 겹칩니다 — 정규식 둘이 같은 숫자를 가리킵니다.")
    return edits, changes, problems


def rewrite(html: str, bt: dict):
    """(새 HTML, 고친 내용, 막힌 이유). 막히면 새 HTML 은 원래 그대로다."""
    edits, changes, problems = plan(html, bt)
    if problems:
        return html, [], problems
    out = html
    for start, end, want in sorted(edits, reverse=True):
        out = out[:start] + want + out[end:]
    # 고친 글을 다시 읽어 모든 항목이 정확히 새 값인지 본다. 아니면 고친 것을 버린다.
    txt = prose(out)
    for name, rk, re_, actual, _tol, dp in build(bt):
        for lang, pattern in (("ko", rk), ("en", re_)):
            m = re.search(pattern, txt[lang])
            if not m or m.group(1) != written(actual, dp):
                return html, [], [f"{name}({LANG[lang]}) 고쳐 쓴 뒤 다시 읽은 값이 새 값과 다릅니다."]
    return out, changes, []


def save(path: pathlib.Path, text: str) -> None:
    """임시 파일을 다 쓴 뒤에 바꿔 끼운다 — 중간에 끊겨도 반쪽 파일이 안 남는다."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".about-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        os.chmod(tmp, path.stat().st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="설명 글(.about)의 숫자 대조")
    ap.add_argument("--write", action="store_true",
                    help="허용 범위 안에서 움직인 숫자를 두 언어 같이 새 값으로 고쳐 쓴 뒤 대조")
    a = ap.parse_args(argv)
    # 바이트 그대로 읽고 쓴다 — 줄바꿈 모양까지 원래대로 두고 숫자 글자만 바꾸려고.
    html = HTML.read_bytes().decode("utf-8")
    bt = json.loads(BT.read_text(encoding="utf-8"))
    if a.write:
        new, changes, problems = rewrite(html, bt)
        if problems:
            print("설명 글을 고쳐 쓰지 않았습니다 — 사람이 문단을 봐야 합니다.")
            for problem in problems:
                print(f"  · {problem}")
            print()
            try:
                report(html, bt)
            except SystemExit as stop:  # 숫자가 든 문장을 못 찾으면 대조표도 거기서 멈춘다
                print(stop.code)
            return 1
        if new != html:
            save(HTML, new)
            print(f"숫자 {len(changes)}곳을 새 값으로 고쳐 썼습니다.")
            for name, lang, have, want in changes:
                print(f"  {name}({LANG[lang]}) {have} → {want}")
        else:
            print("고칠 숫자가 없습니다.")
        print()
        html = new
    return report(html, bt)


if __name__ == "__main__":
    sys.exit(main())
