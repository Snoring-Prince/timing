"""설명 글 숫자 고쳐 쓰기(check_about.py --write) — 네트워크·알림 없이."""
import ast
import contextlib
import copy
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_about as ca  # noqa: E402

PAGE = (ROOT / "timing/index.html").read_bytes().decode("utf-8")
DATA = json.loads((ROOT / "data/backtest.json").read_text(encoding="utf-8"))
WORKFLOW = (ROOT / ".github/workflows/update-backtest.yml").read_text(encoding="utf-8")


def old_prose(html):
    """고쳐 쓰기 전의 prose() 그대로 — 새 구현이 글자까지 같은지 대조하는 자."""
    i = html.index('<section class="panel about">')
    about = html[i: html.index("</section>", i)]
    out = {}
    for lang in ("ko", "en"):
        m = re.search(r'<div class="prose" data-lang="%s">([\s\S]*?)\n    </div>' % lang, about)
        t = re.sub(r"<[^>]+>", "", m.group(1))
        t = t.replace("&amp;", "&").replace("&nbsp;", " ")
        out[lang] = re.sub(r"\s+", " ", t).strip()
    return out


def drifted(fng_days=0, vix_days=0, avg=0.0, med=0.0, win24=0.0, window=0):
    """실제 백테스트 자료에서 몇 값만 옮긴 것 — 표본이 한 주 늘어난 모양."""
    bt = copy.deepcopy(DATA)
    curve = bt["indices"]["spx"]["curve"]
    y = curve["fng"]["h"]["1Y"]
    curve["fng"]["days"] += fng_days
    curve["vix"]["days"] += vix_days
    y["avg"][0] = round(y["avg"][0] + avg, 2)
    y["med"][0] = round(y["med"][0] + med, 2)
    y["win"][24] = round(y["win"][24] + win24, 1)
    for axis in bt["axes"]:
        if axis["key"] == "fng":
            axis["window"] += window
    return bt


def written_now(bt):
    """자료가 글에 쓰게 할 값 — 항목 이름마다(한·영이 같은 값을 쓴다)."""
    return {name: ca.written(actual, dp) for name, _, _, actual, _, dp in ca.build(bt)}


def page_days(page=PAGE):
    """글에 지금 적힌 공포탐욕 전체 일수. **이번 주 숫자를 시험에 박아 두지 않는다** —
    봇이 매주 이 숫자를 고쳐 쓰므로 박아 두면 다음 주에 깨진다(2026-12-06 첫 고쳐 쓰기
    뒤 3,908 을 박아 둔 세 건이 실패했다)."""
    return re.search(r"3일부터 ([\d,]+)일</b>", page).group(1)


def number_runs(text):
    return re.findall(r"[\d,.]+", text)


def masked(text):
    return re.sub(r"[\d,.]+", "#", text)


def quiet(fn, *args, **kwargs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = fn(*args, **kwargs)
        except SystemExit as stop:
            code = stop.code if isinstance(stop.code, int) else 1
    return code, out.getvalue()


class Files:
    """임시 폴더에 화면·자료를 복사하고 스크립트가 그쪽을 보게 한다 — 진짜 파일은 안 건드림."""

    def __init__(self, page=PAGE, bt=DATA):
        self.dir = tempfile.TemporaryDirectory()
        self.html = Path(self.dir.name) / "index.html"
        self.bt = Path(self.dir.name) / "backtest.json"
        self.html.write_bytes(page.encode("utf-8"))
        self.bt.write_text(json.dumps(bt), encoding="utf-8")
        self.patches = [patch.object(ca, "HTML", self.html), patch.object(ca, "BT", self.bt)]

    def __enter__(self):
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()
        self.dir.cleanup()


class Flatten(unittest.TestCase):
    def test_the_flattened_text_is_what_the_old_prose_gave(self):
        self.assertEqual(ca.prose(PAGE), old_prose(PAGE))
        edge = ('<section class="panel about"><div class="prose" data-lang="ko">\n'
                '  <p> a&amp;nbsp;b &nbsp; c<b>1</b>2 <>x &amp;amp; </p>  \n    </div>'
                '<div class="prose" data-lang="en">\n<i>&nbsp;</i> z \t&amp;<br/>q  \n    </div></section>')
        self.assertEqual(ca.prose(edge), old_prose(edge))

    def test_every_flattened_character_points_back_at_its_source(self):
        for text, where in ca.blocks(PAGE).values():
            self.assertEqual(len(text), len(where))
            for ch, at in zip(text, where):
                if ch == " ":
                    self.assertTrue(PAGE[at].isspace() or PAGE.startswith("&nbsp;", at))
                elif ch == "&":
                    self.assertTrue(PAGE.startswith("&amp;", at) or PAGE[at] == "&")
                else:
                    self.assertEqual(PAGE[at], ch)


class Rewrite(unittest.TestCase):
    def test_a_normal_week_rewrites_only_the_numbers_in_both_languages(self):
        # 기준은 자료와 맞춘 글이다 — 글과 자료가 어긋난 것은 아래 '커밋된 글' 시험이 따로 잡는다.
        base, _, synced = ca.rewrite(PAGE, DATA)
        self.assertEqual(synced, [])
        bt = drifted(fng_days=5, vix_days=5, avg=0.4, med=0.3, win24=1.4)
        new, changes, problems = ca.rewrite(base, bt)
        self.assertEqual(problems, [])
        # 문장·태그·줄바꿈은 한 글자도 안 바뀌고, 숫자 덩어리만 바뀐다.
        self.assertEqual(masked(new), masked(base))
        moved = [(a, b) for a, b in zip(number_runs(base), number_runs(new)) if a != b]
        self.assertEqual(len(moved), len(changes))
        # 어느 항목이 바뀌는지는 반올림 자리에 따라 주마다 다르다 — 자료에서 센다.
        before, after = written_now(DATA), written_now(bt)
        names = sorted({(name, lang) for name, lang, _, _ in changes})
        expected = sorted((name, lang) for name in before if before[name] != after[name]
                          for lang in ("ko", "en"))
        self.assertEqual(names, expected)
        self.assertIn(("공포탐욕 전체 일수", "ko"), names)
        self.assertIn(("VIX+SPY 전체 일수", "en"), names)
        # 고친 글에 적히는 꼴은 자료에서 따로 만들어 대조한다(천 단위 쉼표·소수 둘째 자리·반올림).
        curve = bt["indices"]["spx"]["curve"]
        y = curve["fng"]["h"]["1Y"]
        days = f'{curve["fng"]["days"]:,}'
        text = ca.prose(new)
        self.assertIn(f"3일부터 {days}일입니다", text["ko"])
        self.assertIn(f"covers {days} days from 3 January 2011", text["en"])
        self.assertIn(f"평균 수익률은 +{y['avg'][0]:.2f}%", text["ko"])
        self.assertIn(f"사면 {round(y['avg'][0])}% 번다", text["ko"])
        self.assertIn(f"make {round(y['avg'][0])}%", text["en"])
        self.assertIn(f"24 는 {round(y['win'][24])}%", text["ko"])
        # 고친 뒤의 대조는 경고도 없이 '전부 맞습니다'.
        code, out = quiet(ca.report, new, bt)
        self.assertEqual(code, 0)
        self.assertIn("전부 맞습니다.", out)
        self.assertNotIn("경고", out)

    def test_a_second_run_changes_nothing_and_keeps_the_bytes(self):
        with Files(bt=drifted(fng_days=5, vix_days=5)) as f:
            code, out = quiet(ca.main, ["--write"])
            self.assertEqual(code, 0)
            self.assertIn("숫자 4곳을 새 값으로 고쳐 썼습니다.", out)
            once = f.html.read_bytes()
            code, out = quiet(ca.main, ["--write"])
            self.assertEqual(code, 0)
            self.assertIn("고칠 숫자가 없습니다.", out)
            self.assertEqual(f.html.read_bytes(), once)

    def test_windows_line_endings_survive_a_rewrite(self):
        # 사용자 PC(Windows)에서 받은 사본은 줄바꿈이 CRLF 일 수 있다 — 숫자만 바뀌어야 한다.
        crlf = PAGE.replace("\n", "\r\n")
        with Files(page=crlf, bt=drifted(fng_days=5)) as f:
            code, out = quiet(ca.main, ["--write"])
            self.assertEqual(code, 0, out)
            self.assertIn("숫자 2곳을 새 값으로 고쳐 썼습니다.", out)
            new = f.html.read_bytes().decode("utf-8")
        self.assertEqual(new.count("\r\n"), crlf.count("\r\n"))
        self.assertEqual(masked(new), masked(crlf))

    def test_the_committed_page_is_exactly_what_the_bot_would_write(self):
        # 주간 작업이 자료와 글을 같은 실행에서 고쳐 쓰므로 늘 같아야 한다.
        # 이것이 실패하면 `python scripts/check_about.py --write` 를 돌려 같이 커밋한다.
        new, changes, problems = ca.rewrite(PAGE, DATA)
        hint = "글과 자료가 어긋났습니다 — python scripts/check_about.py --write 를 돌려 같이 커밋하세요."
        self.assertEqual((problems, changes), ([], []), hint)
        self.assertEqual(new, PAGE, hint)


class Refusals(unittest.TestCase):
    """하나라도 막히면 아무것도 안 고친다 — 이번 주 숫자와 지난주 숫자가 섞이지 않게."""

    def refused(self, bt, page=PAGE, expect=""):
        with Files(page=page, bt=bt) as f:
            before = f.html.read_bytes()
            code, out = quiet(ca.main, ["--write"])
            self.assertEqual(code, 1, out)
            self.assertIn("설명 글을 고쳐 쓰지 않았습니다", out)
            self.assertIn(expect, out)
            self.assertEqual(f.html.read_bytes(), before)
            return out

    def test_a_large_jump_writes_nothing_not_even_the_small_moves(self):
        out = self.refused(drifted(fng_days=100, vix_days=5), expect="공포탐욕 전체 일수(한국어)")
        self.assertIn("크게 움직였습니다", out)
        self.assertNotIn("고쳐 썼습니다", out)

    def test_settings_written_in_the_text_never_move_on_their_own(self):
        self.refused(drifted(window=1), expect="창 크기(±N)")

    def test_a_broken_claim_writes_nothing(self):
        broken = [("평균이 중앙값보다 훨씬 크다 (그래서 중앙값으로 긋는다)", False, "평균 12.00% · 중앙값 11.00%")]
        with patch.object(ca, "claims", return_value=broken):
            out = self.refused(drifted(fng_days=5), expect="논지가 깨졌습니다")
        self.assertIn("문단을 다시 써야 합니다", out)

    def test_the_real_claims_notice_a_mean_that_no_longer_stands_out(self):
        held = {name: ok for name, ok, _ in ca.claims(drifted(med=5.0))}
        self.assertFalse(held["평균이 중앙값보다 훨씬 크다 (그래서 중앙값으로 긋는다)"])

    def test_a_reworded_sentence_writes_nothing(self):
        n = page_days()
        page = PAGE.replace(f"3일부터 {n}일</b>입니다", f"3일부터 약 {n}일</b>입니다", 1)
        self.assertNotEqual(page, PAGE)
        out = self.refused(drifted(fng_days=5), page=page, expect="못 찾았습니다")
        self.assertIn("정규식도 같이 고쳐 주세요", out)

    def test_a_number_split_by_markup_is_left_for_a_person(self):
        n = page_days()
        page = PAGE.replace(f"3일부터 {n}일</b>", f"3일부터 {n[:3]}<i>{n[3:]}</i>일</b>", 1)
        self.assertNotEqual(page, PAGE)
        self.assertEqual(ca.prose(page), ca.prose(PAGE))
        self.refused(drifted(fng_days=5), page=page, expect="한 덩어리가 아닙니다")


def step_script(name):
    """워크플로에서 이름이 `name` 인 단계의 run: 본문."""
    lines = WORKFLOW.splitlines()
    at = lines.index(f"      - name: {name}")
    run = next(k for k in range(at + 1, len(lines)) if lines[k].startswith("        run: |"))
    body = []
    for line in lines[run + 1:]:
        if line.strip() and not line.startswith("          "):
            break
        body.append(line[10:])
    return "\n".join(body)


class Workflow(unittest.TestCase):
    def test_data_is_saved_before_the_text_is_rewritten(self):
        order = [WORKFLOW.index(f"      - name: {n}") for n in
                 ("백테스트 계산", "결과 저장", "설명 글 숫자 고쳐 쓰기", "고친 설명 글 저장", "실패하면 텔레그램으로")]
        self.assertEqual(order, sorted(order))
        self.assertIn("python scripts/check_about.py --write 2>&1 | tee /tmp/about.txt", WORKFLOW)
        self.assertIn("set -o pipefail\n          python scripts/backtest.py", WORKFLOW)
        self.assertIn("id: about", WORKFLOW)
        self.assertIn("test_about.py", (ROOT / ".github/workflows/check.yml").read_text(encoding="utf-8"))

    def test_the_text_commit_holds_only_the_page_and_skips_when_nothing_moved(self):
        script = step_script("고친 설명 글 저장")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            remote, work = tmp / "remote.git", tmp / "work"

            def git(*args):
                return subprocess.run(["git", *args], cwd=work, check=True,
                                      capture_output=True, text=True).stdout

            subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
            work.mkdir()
            git("init", "-q")
            git("checkout", "-q", "-b", "main")
            git("remote", "add", "origin", str(remote))
            git("config", "user.name", "t")
            git("config", "user.email", "t@example.invalid")
            (work / "timing").mkdir()
            (work / "data").mkdir()
            (work / "timing/index.html").write_text("3,904", encoding="utf-8")
            (work / "data/backtest.json").write_text("{}", encoding="utf-8")
            git("add", "-A")
            git("commit", "-qm", "base")
            git("push", "-q", "-u", "origin", "main")

            def save():
                return subprocess.run(["bash", "-eo", "pipefail", "-c", script], cwd=work,
                                      check=True, capture_output=True, text=True).stdout

            self.assertIn("바뀐 숫자 없음", save())
            self.assertEqual(git("rev-list", "--count", "HEAD").strip(), "1")
            (work / "timing/index.html").write_text("3,908", encoding="utf-8")
            (work / "stray.txt").write_text("not for this commit", encoding="utf-8")
            save()
            self.assertTrue(git("log", "-1", "--format=%s").startswith("설명 글 숫자 갱신 "))
            self.assertEqual(git("show", "--name-only", "--format=", "HEAD").split(), ["timing/index.html"])
            pushed = subprocess.run(["git", "--git-dir", str(remote), "show", "main:timing/index.html"],
                                    check=True, capture_output=True, text=True).stdout
            self.assertEqual(pushed, "3,908")

    def test_the_alert_title_names_the_step_that_stopped(self):
        script = step_script("실패하면 텔레그램으로")
        self.assertIn("if: failure()", WORKFLOW)
        self.assertIn("ABOUT: ${{ steps.about.outcome }}", WORKFLOW)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "scripts").mkdir()
            (tmp / "bin").mkdir()
            calls = tmp / "calls.txt"
            (tmp / "scripts/notify.py").write_text(
                "import sys\nopen(%r, 'a', encoding='utf-8').write(repr(sys.argv[1:]) + '\\n')\n" % str(calls),
                encoding="utf-8")
            os.symlink(sys.executable, tmp / "bin/python")
            (tmp / "backtest.txt").write_text("Yahoo 응답 없음\n", encoding="utf-8")
            body = script.replace("/tmp/", f"{tmp}/")
            env = {**os.environ, "PATH": f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}"}
            titles = {}
            for outcome in ("failure", "success", "skipped"):
                calls.write_text("", encoding="utf-8")
                subprocess.run(["bash", "-e", "-c", body], cwd=tmp, check=True,
                               env={**env, "ABOUT": outcome}, capture_output=True, text=True)
                args = ast.literal_eval(calls.read_text(encoding="utf-8").strip())
                titles[outcome] = args[args.index("--title") + 1]
                if outcome == "failure":
                    self.assertEqual(args[args.index("--body-file") + 1], f"{tmp}/about.txt")
                if outcome == "skipped":
                    tail = Path(args[args.index("--body-file") + 1]).read_text(encoding="utf-8")
                    self.assertIn("Yahoo 응답 없음", tail)
            self.assertEqual(titles, {"failure": "설명 글을 사람이 고쳐야 합니다",
                                      "success": "고친 설명 글을 저장하지 못했습니다",
                                      "skipped": "백테스트 갱신이 실패했습니다"})


if __name__ == "__main__":
    unittest.main()
