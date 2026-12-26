import contextlib
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPT))
spec = importlib.util.spec_from_file_location("prices", SCRIPT / "fetch_prices.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
REAL_ALERT = p.STOPPED_ALERT


def setUpModule():
    # main() 은 지난 쪽지를 지운다. 시험이 저장소 루트의 진짜 자리를 건드리지 않게 임시 폴더로 돌린다.
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    fake = patch.object(p, "STOPPED_ALERT", Path(folder.name)/"stopped-alert.txt")
    fake.start()
    unittest.addModuleCleanup(fake.stop)


def chart(currency="USD", symbol="AAPL", closes=None):
    dates = ["2026-09-16", "2026-09-17", "2026-09-18"]
    return {"chart": {"result": [{"meta": {"currency": currency, "symbol": symbol},
        "timestamp": [int(dt.datetime.fromisoformat(d+"T13:30:00+00:00").timestamp()) for d in dates],
        "indicators": {"quote": [{"close": closes or [100, 101, 102]}],
                       "adjclose": [{"adjclose": [80, 81, 82]}]}}], "error": None}}


class PricesTests(unittest.TestCase):
    def test_pre_1970_listing_dates_work_on_windows(self):
        self.assertEqual(p.from_epoch(-252460800).date(), dt.date(1962, 1, 1))

    def test_closing_prices_exclude_current_bar_before_evening_and_use_no_dividends(self):
        values, _ = p.parse_chart(chart(), "AAPL", dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC))
        self.assertEqual(values, [("2026-09-16", 100), ("2026-09-17", 101)])
        values, _ = p.parse_chart(chart(), "AAPL", dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC))
        self.assertEqual(values[-1], ("2026-09-18", 102))

    def test_currency_symbol_and_invalid_prices(self):
        for payload in [chart(currency="EUR"), chart(symbol="GOOG")]:
            with self.assertRaises(ValueError):
                p.parse_chart(payload, "AAPL", dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC))
        values, _ = p.parse_chart(chart(closes=[None, -1, 102]), "AAPL", dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC))
        self.assertEqual(values, [("2026-09-18", 102)])

    def test_incremental_merge_retains_history_and_overwrites_recent_corrections(self):
        old = {"values": [["2012-01-03", 10], ["2026-09-16", 100]], "splits": {}}
        got = p.merge_series(old, [("2026-09-16", 101), ("2026-09-17", 102)], {}, "2011-01-01", False)
        self.assertEqual(got["values"], [["2012-01-03", 10], ["2026-09-16", 101], ["2026-09-17", 102]])

    def test_changed_split_basis_requires_full_refresh_and_truncation_is_rejected(self):
        old = {"values": [[f"2025-01-{i:02d}", 100] for i in range(1, 21)], "splits": {}}
        with self.assertRaises(ValueError):
            p.merge_series(old, [("2026-09-17", 50)], {"2026-09-17": "2:1"}, "2011-01-01", False)
        with self.assertRaises(ValueError):
            p.merge_series(old, [("2026-09-17", 50)], {}, "2011-01-01", True)
        with self.assertRaises(ValueError):
            p.merge_series(old, [("2025-01-01", 50)], {}, "2011-01-01", True)

    def test_investor_books_share_cache_but_share_classes_remain_separate(self):
        h = lambda c: {"cusip": c, "shares": 10, "value": 100, "name": "Issuer", "class": "CL A"}
        books = [{"quarters": [{"period": "2025-12-31", "holdings": [h("123456100")]},
                                {"period": "2026-03-31", "holdings": [h("123456200")]}]},
                 {"quarters": [{"period": "2026-03-31", "holdings": [h("123456200"), h("123456300")]}]}]
        self.assertEqual(set(p.required_cusips(books)), {"123456200", "123456300"})

    def test_failed_download_keeps_saved_series(self):
        old = {"series": {"123456100": {"ticker": "OLD", "values": [["2026-09-17", 100]], "splits": {}}}}
        with patch.object(p, "request", side_effect=ValueError("offline")), patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old,
                                       dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC))
        self.assertEqual(result["series"], old["series"])
        self.assertEqual(len(errors), 1)

    def test_foreign_ticker_fallback_does_not_guess_between_share_classes(self):
        # 종류 글자가 적힌 줄은 로고용 옛 티커(GUESS)를 쓰지 않고 이름 검색만 한다.
        required = {"G12345100": {"name": "Issuer", "class": "CL A"}}
        with patch.object(p, "request", return_value=[{}]) as req, patch("builtins.print"):
            self.assertEqual(p.resolve(list(required), required, {"G12345100": "GUESS"}), {})
        self.assertEqual([c.args[0].rsplit("/", 1)[-1] for c in req.call_args_list], ["mapping", "search"])

    def test_ny_registry_shares_map_through_the_verified_ticker(self):
        # ASML(네덜란드)은 미국에서 본주 그대로 '뉴욕 등록주'로 거래된다.
        # CINS 로는 OpenFIGI 가 모르고, 옛 규칙은 'COM' 만 받아서 떨어졌다.
        required = {"N07059210": {"name": "ASML HLDG NV", "class": "N Y REGISTRY SHS"}}
        # 러너가 받은 OpenFIGI 응답 그대로(2026-09-28, Update Titans Prices #9 로그).
        # 첫 판은 이 모양을 짐작으로 적어서(이름 'ASML HOLDING NV') 검사는 통과하고
        # 실제로는 떨어졌다 — 짐작한 응답으로 짠 검사는 짐작을 검사할 뿐이다.
        row = {"figi": "BBG000K6MRN4", "name": "ASML HOLDING NV-NY REG SHS", "ticker": "ASML",
               "exchCode": "US", "compositeFIGI": "BBG000K6MRN4", "securityType": "NY Reg Shrs",
               "marketSector": "Equity", "shareClassFIGI": "BBG001SCG0R3",
               "securityType2": "Depositary Receipt", "securityDescription": "ASML"}
        with patch.object(p, "request", side_effect=[[{}], [{"data": [row]}]]):
            self.assertEqual(p.resolve(list(required), required, {"N07059210": "ASML"}), {"N07059210": "ASML"})

    def test_domicile_tag_in_the_figi_name_is_not_part_of_the_issuer(self):
        # 누뱅크(케이맨 법인). OpenFIGI 는 이름 뒤에 `/소재지` 와 종류 꼬리를 같이 단다.
        # 러너가 받은 응답 그대로(2026-09-29, Update Titans Prices #24 로그).
        required = {"G6683N103": {"name": "NU Holdings Ltd", "class": "Common Stock"}}
        row = {"figi": "BBG0136WM1M4", "name": "NU HOLDINGS LTD/CAYMAN ISL-A", "ticker": "NU",
               "exchCode": "US", "compositeFIGI": "BBG0136WM1M4", "securityType": "Common Stock",
               "marketSector": "Equity", "shareClassFIGI": "BBG0136WM2Y9",
               "securityType2": "Common Stock", "securityDescription": "NU"}
        with patch.object(p, "request", side_effect=[[{}], [{"data": [row]}]]):
            self.assertEqual(p.resolve(list(required), required, {"G6683N103": "NU"}), {"G6683N103": "NU"})
        # 소재지만 뗀다 — 다른 회사, B·C 꼬리, 예탁증서(SDR)는 그대로 떨어진다.
        self.assertFalse(p.same_issuer("NU HOLDINGS LTD/CAYMAN ISL-A", "NU Skin Enterprises Inc"))
        self.assertFalse(p.same_issuer("LIBERTY GLOBAL LTD/BERMUDA-C", "Liberty Global Ltd"))
        # Octave Intelligence 는 미국에서 스웨덴 예탁증서로만 거래된다(같은 로그) — 안 붙인다.
        sdr = dict(row, name="OCTAVE INTELLIGENCE PLC-SDR", ticker="OCTLF", securityType="SDR",
                   securityType2="Depositary Receipt", shareClassFIGI="BBG0219HXHR5")
        octave = {"G22845104": {"name": "Octave Intelligence PLC", "class": "Common Stock"}}
        with patch.object(p, "request", side_effect=[[{}], [{"data": [sdr]}]]), patch("builtins.print"):
            self.assertEqual(p.resolve(list(octave), octave, {"G22845104": "OCTLF"}), {})

    def test_registry_fallback_still_refuses_adrs_classes_and_other_names(self):
        required = {"N07059210": {"name": "ASML HLDG NV", "class": "N Y REGISTRY SHS"}}
        adr = {"ticker": "ASML", "name": "ASML HOLDING NV", "securityType": "ADR",
               "securityType2": "Depositary Receipt", "shareClassFIGI": "X"}
        other = {"ticker": "ASML", "name": "ASM INTERNATIONAL NV-NY REG SHS", "securityType": "NY Reg Shrs",
                 "securityType2": "Depositary Receipt", "shareClassFIGI": "Y"}
        for bad in (adr, other):
            with patch.object(p, "request", side_effect=[[{}], [{"data": [bad]}]]):
                self.assertEqual(p.resolve(list(required), required, {"N07059210": "ASML"}), {})
        for cls in ("SHS CL A", "ORD SHS CL A", "SPONSORED ADR", "PFD SHS", "UNIT 12/20/2025"):
            with self.subTest(cls=cls):
                req = {"N07059210": {"name": "ASML HLDG NV", "class": cls}}
                with patch.object(p, "request", return_value=[{}]) as call, patch("builtins.print"):
                    self.assertEqual(p.resolve(list(req), req, {"N07059210": "ASML"}), {})
                # 옛 티커로 묻는 길(TICKER)은 어느 것도 안 탄다. 종류 글자 줄만 이름 검색.
                asked = [c.args[0].rsplit("/", 1)[-1] for c in call.call_args_list]
                self.assertEqual(asked, ["mapping", "search"] if "CL A" in cls else ["mapping"])

    def test_mapping_outage_does_not_block_existing_ticker_updates(self):
        previous = {"series": {"123456100": {"ticker": "AAPL", "values": [["2026-09-15", 99]], "splits": {}}}}
        required = {c: {"name": "Issuer", "class": "COM"} for c in ["123456100", "654321100"]}
        with patch.object(p, "resolve", side_effect=ValueError("offline")), patch.object(p, "request", return_value=chart()), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, previous, dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC))
        self.assertEqual(result["series"]["123456100"]["values"][-1], ["2026-09-18", 102])
        self.assertNotIn("654321100", result["series"])
        self.assertEqual(len(errors), 2)

    def test_new_split_downloads_all_history_instead_of_mixing_price_bases(self):
        payload = chart(closes=[50, 50.5, 51])
        row = payload["chart"]["result"][0]
        row["events"] = {"splits": {"new": {"date": row["timestamp"][-1], "numerator": 2, "denominator": 1}}}
        old = {"series": {"123456100": {"ticker": "AAPL", "values": [["2026-09-16", 100], ["2026-09-17", 101]], "splits": {}}}}
        with patch.object(p, "request", return_value=payload) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old,
                                       dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC))
        self.assertEqual(errors, [])
        self.assertEqual(req.call_count, 2)
        self.assertEqual(result["series"]["123456100"]["values"][0][1], 50)
        self.assertEqual(result["series"]["123456100"]["splits"], {"2026-09-18": "2:1"})

    def test_full_refresh_scans_splits_from_listing_but_stores_only_the_window(self):
        # 15년 창 밖의 분할이 실려 오고, 옛 종가는 저장되지 않는다.
        now = dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC)
        dates = ["1985-06-03", "2026-09-16", "2026-09-17", "2026-09-18"]
        payload = chart()
        row = payload["chart"]["result"][0]
        row["timestamp"] = [int(dt.datetime.fromisoformat(d+"T13:30:00+00:00").timestamp()) for d in dates]
        row["indicators"]["quote"][0]["close"] = [5, 100, 101, 102]
        row["events"] = {"splits": {"old": {"date": row["timestamp"][0], "numerator": 3, "denominator": 1}}}
        # 이 흉내 응답은 바가 네 개뿐이라 상장일을 주면 길이 검사에 걸린다.
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=payload) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, {}, now,
                                       since={"123456100": "1985-06-03"})
        self.assertEqual(errors, [])
        asked = int(dt.datetime.combine(dt.date(1985, 6, 3), dt.time(), p.NY).timestamp())
        self.assertIn(f"period1={asked}", req.call_args[0][0])
        row = result["series"]["123456100"]
        # 마지막 날은 아직 장중이라 빠진다(기존 컷오프). 1985 년 바는 창 밖이라 빠진다.
        self.assertEqual([day for day, _ in row["values"]], dates[1:3])
        self.assertEqual(row["splits"], {"1985-06-03": "3:1"})
        self.assertEqual(row["splitsFrom"], "1985-06-03")

    def test_depth_comes_from_the_first_filing_that_holds_it(self):
        books = [{"quarters": [{"period": "2005-03-31", "holdings": [{"cusip": "A"}, {"cusip": "B"}]},
                               {"period": "2001-06-30", "holdings": [{"cusip": "A"}]}]},
                 {"quarters": [{"period": "2015-12-31", "holdings": [{"cusip": "B"}, {"cusip": "C"}]}]}]
        self.assertEqual(p.first_seen(books), {"A": "2001-06-30", "B": "2005-03-31", "C": "2015-12-31"})

    def test_an_older_investor_joining_later_makes_us_dig_again(self):
        # 1998년부터 들고 있던 투자자가 나중에 등록되면, 2011년까지만 훑어 둔
        # 종목도 그만큼 더 파야 한다. 표식만 보고 넘기면 영영 추측으로 남는다.
        now = dt.datetime(2026, 9, 19, 19, tzinfo=p.UTC)          # 토요일 = 전체 재수집
        old = {"series": {"123456100": {"ticker": "AAPL", "splitsFrom": "2011-09-12",
                                        "values": [["2026-09-16", 100], ["2026-09-17", 101]],
                                        "splits": {}}}}
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=chart()) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old, now,
                                       since={"123456100": "1998-12-31"})
        self.assertEqual(errors, [])
        asked = int(dt.datetime.combine(dt.date(1998, 12, 31), dt.time(), p.NY).timestamp())
        self.assertIn(f"period1={asked}", req.call_args[0][0])
        self.assertEqual(result["series"]["123456100"]["splitsFrom"], "1998-12-31")

    def test_a_newcomer_still_gets_the_full_fifteen_year_window(self):
        # 올해 처음 들어온 종목이라고 올해치만 받으면 가격선이 토막난다.
        now = dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC)
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=chart()) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, {}, now,
                                       since={"123456100": "2026-06-30"})
        self.assertEqual(errors, [])
        window = p.years_before(dt.date(2026, 9, 18))-dt.timedelta(days=7)
        self.assertIn(f"period1={int(dt.datetime.combine(window, dt.time(), p.NY).timestamp())}",
                      req.call_args[0][0])
        self.assertEqual(result["series"]["123456100"]["splitsFrom"], window.isoformat())

    def test_a_scanned_ticker_does_not_redownload_forty_years_every_week(self):
        # 옛 분할은 변하지 않는다. 이미 훑어 둔 종목은 주 1회 전체 재수집에서도
        # 15년 창만 받고, 창 밖 분할은 저장된 책에서 되살린다.
        saturday = dt.datetime(2026, 9, 19, 19, tzinfo=p.UTC)
        self.assertEqual(saturday.weekday(), 5)
        old = {"series": {"123456100": {"ticker": "AAPL", "splitsFrom": "1985-06-03",
                                        "values": [["2026-09-16", 100], ["2026-09-17", 101]],
                                        "splits": {"1985-06-03": "3:1"}}}}
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=chart()) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old, saturday,
                                       since={"123456100": "1985-06-03"})
        self.assertEqual((errors, req.call_count), ([], 1))
        asked = int(dt.datetime.combine(
            p.years_before(dt.date(2026, 9, 19))-dt.timedelta(days=7), dt.time(), p.NY).timestamp())
        deep = int(dt.datetime.combine(dt.date(1985, 6, 3), dt.time(), p.NY).timestamp())
        self.assertIn(f"period1={asked}", req.call_args[0][0])
        self.assertNotIn(f"period1={deep}", req.call_args[0][0])
        row = result["series"]["123456100"]
        self.assertEqual(row["splits"], {"1985-06-03": "3:1"})
        self.assertEqual(row["splitsFrom"], "1985-06-03")

    def test_a_renamed_ticker_is_scanned_from_listing_again(self):
        # 표식은 그 티커의 것이다. 종목이 바뀌면 남의 분할을 물려받으면 안 된다.
        old = {"series": {"123456100": {"ticker": "OLD", "splitsFrom": "1985-06-03",
                                        "values": [["2026-09-16", 100]], "splits": {"1985-06-03": "3:1"}}}}
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=chart()), patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old,
                                       dt.datetime(2026, 9, 19, 19, tzinfo=p.UTC))
        self.assertEqual(errors, [])
        self.assertEqual(result["series"]["123456100"]["splits"], {})

    def test_incremental_run_keeps_the_deep_scan_marker_and_old_splits(self):
        old = {"series": {"123456100": {"ticker": "AAPL", "splitsFrom": "1985-06-03",
                                        "values": [["2026-09-16", 100]], "splits": {"1985-06-03": "3:1"}}}}
        with patch.object(p, "request", return_value=chart()) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old,
                                       dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC))
        self.assertEqual((errors, req.call_count), ([], 1))
        row = result["series"]["123456100"]
        self.assertEqual(row["splitsFrom"], "1985-06-03")
        self.assertEqual(row["splits"], {"1985-06-03": "3:1"})

    def test_a_gutted_window_is_rejected_even_when_the_old_bars_are_plentiful(self):
        # 상장 때부터 받으면 옛 바가 많아 "바가 몇 개냐"는 그물이 헐거워진다.
        # 세는 자리는 **저장하는 15년 창 안**이어야 한다.
        now = dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC)
        days = [f"1985-06-{n:02d}" for n in range(1, 21)] + ["2026-09-16", "2026-09-17"]
        payload = chart()
        row = payload["chart"]["result"][0]
        row["timestamp"] = [int(dt.datetime.fromisoformat(d+"T13:30:00+00:00").timestamp()) for d in days]
        row["indicators"]["quote"][0]["close"] = [5]*20 + [101, 102]
        kept = [[f"2026-09-{n:02d}", 100+n] for n in range(2, 17)]
        old = {"series": {"123456100": {"ticker": "AAPL", "values": kept, "splits": {}}}}
        with patch.object(p, "resolve", return_value={"123456100": "AAPL"}), \
                patch.object(p, "request", return_value=payload), patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old, now, full=True)
        self.assertEqual(len(errors), 1)
        self.assertIn("unexpectedly shorter", errors[0])
        self.assertEqual(result["series"]["123456100"]["values"], kept)

    def test_a_truncated_daily_history_is_rejected_with_the_numbers(self):
        # 2026-10-10 실제로 겪은 일: 토요일 전체 재수집에서 야후가 ET 15년을 달라는
        # 요청에 일봉 52개만 보냈다. 15년치를 지키는 것은 그대로이고, 알림만 보고도
        # 무엇이 왔는지 알 수 있게 숫자가 문구에 있어야 한다.
        now = dt.datetime(2026, 10, 10, 8, 38, tzinfo=p.UTC)          # 토요일 = 전체 재수집
        days, day = [], dt.date(2026, 10, 9)
        while len(days) < 52:
            if day.weekday() < 5:
                days.append(day.isoformat())
            day -= dt.timedelta(days=1)
        days.reverse()
        payload = chart(symbol="ET")
        row = payload["chart"]["result"][0]
        row["meta"]["firstTradeDate"] = int(dt.datetime(2006, 2, 3, 14, 30, tzinfo=p.UTC).timestamp())
        row["timestamp"] = [int(dt.datetime.fromisoformat(d+"T13:30:00+00:00").timestamp()) for d in days]
        row["indicators"]["quote"][0]["close"] = [20.0]*len(days)
        kept = {"ticker": "ET", "splitsFrom": "2011-09-21",
                "values": [["2011-10-03", 8.2575], ["2026-10-08", 20.62]],
                "splits": {"2014-01-27": "2.0:1.0", "2015-07-27": "2.0:1.0"}}
        with patch.object(p, "resolve", return_value={"29273V100": "ET"}), \
                patch.object(p, "request", return_value=payload), patch.object(p.time, "sleep"):
            result, errors = p.collect({"29273V100": {"name": "Energy Transfer", "class": "COM UT"}},
                                       {"series": {"29273V100": kept}}, now)
        self.assertEqual(len(errors), 1)
        self.assertIn("starts too late", errors[0])
        self.assertIn(f"first close {days[0]}", errors[0])
        self.assertIn("52 bars, 52 closes", errors[0])
        self.assertIn("expected from 2011-", errors[0])
        self.assertEqual(result["series"]["29273V100"], kept)

    def test_a_sold_holding_leaves_the_visitor_file(self):
        # 방문자가 받는 파일에 안 쓰는 종목을 쌓지 않는다. 화면이 읽는 것은
        # 지금 보유 종목뿐이라, 팔린 종목의 종가는 한 번도 안 읽힌다.
        old = {"series": {"123456100": {"ticker": "AAPL", "values": [["2026-09-16", 100]], "splits": {}},
                          "999999100": {"ticker": "GONE", "values": [["2026-09-16", 50]], "splits": {}}}}
        with patch.object(p, "request", return_value=chart()), patch.object(p.time, "sleep"):
            result, errors = p.collect({"123456100": {"name": "Issuer", "class": "COM"}}, old,
                                       dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC))
        self.assertEqual(errors, [])
        self.assertEqual(list(result["series"]), ["123456100"])

    def test_a_re_entry_is_scanned_from_its_first_filing_again(self):
        # 팔면서 버렸으므로 다시 들어오면 파일에 없다. 그때는 새 종목과 같은
        # 길로 **처음 공시 분기까지** 다시 훑는다(요청 1번).
        now = dt.datetime(2026, 9, 18, 19, tzinfo=p.UTC)
        old = {"series": {"123456100": {"ticker": "AAPL", "values": [["2026-09-16", 100]], "splits": {}}}}
        required = {c: {"name": "Issuer", "class": "COM"} for c in ["123456100", "999999100"]}
        with patch.object(p, "resolve", return_value={"999999100": "BACK"}), \
                patch.object(p, "request", return_value=chart(symbol="BACK")) as req, \
                patch.object(p.time, "sleep"):
            result, errors = p.collect(required, old, now,
                                       since={"999999100": "2004-03-31", "123456100": "2004-03-31"})
        asked = int(dt.datetime.combine(dt.date(2004, 3, 31), dt.time(), p.NY).timestamp())
        back = [c for c in req.call_args_list if "BACK" in c[0][0]]
        self.assertEqual(len(back), 1)
        self.assertIn(f"period1={asked}", back[0][0][0])
        self.assertEqual(result["series"]["999999100"]["splitsFrom"], "2004-03-31")

    def test_an_unreadable_book_never_empties_the_price_cache(self):
        # 공시책을 한 권도 못 읽으면 보유 목록이 비고, 위 규칙이 파일을 통째로
        # 비운다. 그 전에 멈춰야 한다.
        # **검사는 진짜 파일을 건드리면 안 된다.** 이 가드를 되돌려 확인하는
        # 순간 main() 이 실제 prices.json 을 비워 버린다(실제로 겪었다).
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "prices.json"
            out.write_text('{"series":{"123456100":{}}}', encoding="utf-8")
            with patch.object(p, "books", return_value=[]), patch.object(p, "OUT", out), \
                    patch.object(p.sys, "argv", ["fetch_prices.py"]):
                with self.assertRaises(SystemExit):
                    p.main()
            self.assertIn("123456100", out.read_text(encoding="utf-8"))

    def test_each_investor_file_holds_only_that_investors_latest_holdings(self):
        # 여덟 명이 한 파일을 같이 쓰면 버크셔 화면을 여는 사람도 여덟 명분을
        # 받는다. 투자자 파일에는 **자기 최신 보유**만 들어가야 한다 —
        # 둘이 같이 든 종목은 양쪽에, 옛 분기에만 있던 종목은 어디에도 없다.
        def book(*periods):
            return {"quarters": [{"period": per, "holdings": [
                {"cusip": c, "name": c, "shares": 1, "value": 1} for c in cs]} for per, cs in periods]}
        a = book(("2026-03-31", ["OLD000100"]), ("2026-06-30", ["SHARED100", "ONLYA0100"]))
        b = book(("2026-06-30", ["SHARED100", "ONLYB0100"]))
        cache = {"method": "split-adjusted-close", "series": {
            c: {"ticker": c, "values": [["2026-09-18", 1]]}
            for c in ["SHARED100", "ONLYA0100", "ONLYB0100", "OLD000100"]}}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(p.publish(cache, [("a", a), ("b", b)], folder), ["a", "b"])
            got = {s: set(json.loads((folder/f"{s}.json").read_text())["series"]) for s in "ab"}
            self.assertEqual(got, {"a": {"SHARED100", "ONLYA0100"}, "b": {"SHARED100", "ONLYB0100"}})
            # 내용이 같으면 다시 쓰지 않는다 — 안 그러면 매일 빈 커밋이 생긴다.
            self.assertEqual(p.publish(cache, [("a", a), ("b", b)], folder), [])

    def test_publish_only_writes_investor_files_without_downloading(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, folder = Path(tmp)/"prices.json", Path(tmp)/"prices"
            out.write_text(json.dumps({"method": "split-adjusted-close", "series": {
                "123456100": {"ticker": "AAPL", "values": [["2026-09-18", 1]]}}}), encoding="utf-8")
            book = {"quarters": [{"period": "2026-06-30", "holdings": [
                {"cusip": "123456100", "name": "A", "shares": 1, "value": 1}]}]}
            inv = type("Inv", (), {"slug": "x", "output": out})()
            with patch.object(p.registry, "load", return_value=[inv]), \
                    patch.object(p, "books", return_value=[book]), patch.object(p, "OUT", out), \
                    patch.object(p, "PER", folder), patch.object(p, "request") as req, \
                    patch.object(p.sys, "argv", ["fetch_prices.py", "--publish"]), \
                    patch("builtins.print"):
                p.main()
            req.assert_not_called()
            self.assertIn("123456100", (folder/"x.json").read_text())

    def test_a_just_registered_investor_waits_but_a_lost_book_still_stops(self):
        # 등록만 하고 공시를 아직 안 받은 투자자(책도 투자자 파일도 없음)는 건너뛴다.
        # 책만 사라지고 투자자 파일이 남아 있으면 예전처럼 멈춘다 — 그걸 전량 매도로
        # 읽고 가격을 지우면 안 된다.
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out, folder = tmp/"prices.json", tmp/"prices"
            folder.mkdir()
            out.write_text(json.dumps({"method": "split-adjusted-close", "series": {
                "123456100": {"ticker": "AAPL", "values": [["2026-09-18", 1]]}}}), encoding="utf-8")
            (tmp/"old.json").write_text(json.dumps({"quarters": [{"period": "2026-06-30",
                "holdings": [{"cusip": "123456100", "name": "A", "shares": 1, "value": 1}]}]}),
                encoding="utf-8")
            Inv = lambda slug: type("Inv", (), {"slug": slug, "output": tmp/f"{slug}.json", "cik": ""})()
            old, new = Inv("old"), Inv("new")
            run = lambda investors: (
                patch.object(p.registry, "load", return_value=investors), patch.object(p, "OUT", out),
                patch.object(p, "PER", folder), patch.object(p, "request"),
                patch.object(p.sys, "argv", ["fetch_prices.py", "--publish"]), patch("builtins.print"))
            with contextlib.ExitStack() as stack:
                req = [stack.enter_context(c) for c in run([old, new])][3]
                p.main()
            req.assert_not_called()
            self.assertTrue((folder/"old.json").exists())
            self.assertFalse((folder/"new.json").exists())
            (folder/"new.json").write_text("{}", encoding="utf-8")
            with contextlib.ExitStack() as stack:
                for c in run([old, new]):
                    stack.enter_context(c)
                with self.assertRaises(ValueError):
                    p.main()

    def test_february_anniversary_and_winter_close_cutoff(self):
        self.assertEqual(p.years_before(dt.date(2024, 2, 29)), dt.date(2009, 2, 28))
        # 00:30 UTC is only 19:30 ET during standard time, still before cutoff.
        now = dt.datetime(2026, 1, 9, 0, 30, tzinfo=p.UTC)
        payload = chart()
        row = payload["chart"]["result"][0]
        row["timestamp"] = [int(dt.datetime(2026, 1, day, 14, 30, tzinfo=p.UTC).timestamp()) for day in [6, 7, 8]]
        values, _ = p.parse_chart(payload, "AAPL", now)
        self.assertEqual(values[-1][0], "2026-01-07")


# 러너가 받은 OpenFIGI 응답 그대로(2026-09-28, Update Titans Prices #12 로그).
# 오크트리의 해외 법인 A주는 이름 끝에 종류 꼬리가 붙어 와서 떨어졌다.
TORM = {"figi": "BBG00JG0MYJ1", "name": "TORM PLC-A", "ticker": "TRMD", "exchCode": "US",
        "compositeFIGI": "BBG00JG0MYJ1", "securityType": "Common Stock", "marketSector": "Equity",
        "shareClassFIGI": "BBG00CJZ1L61", "securityType2": "Common Stock", "securityDescription": "TRMD"}
LBTY = {"figi": "BBG01K9HZH92", "name": "LIBERTY GLOBAL LTD-A", "ticker": "LBTYA", "exchCode": "US",
        "compositeFIGI": "BBG01K9HZH92", "securityType": "Common Stock", "marketSector": "Equity",
        "shareClassFIGI": "BBG01K9HZHB9", "securityType2": "Common Stock", "securityDescription": "LBTYA"}
XP = {"figi": "BBG00QVJYGM9", "name": "XP INC - CLASS A", "ticker": "XP", "exchCode": "US",
      "compositeFIGI": "BBG00QVJYGM9", "securityType": "Common Stock", "marketSector": "Equity",
      "shareClassFIGI": "BBG00QVJYHP4", "securityType2": "Common Stock", "securityDescription": "XP"}


class UnpricedTests(unittest.TestCase):
    def test_class_a_suffix_maps_but_is_left_for_the_price_check(self):
        for cusip, name, ticker, row in (("G89479102", "TORM PLC", "TRMD", TORM),
                                         ("G61188101", "LIBERTY GLOBAL LTD", "LBTYA", LBTY),
                                         ("G98239109", "XP INC", "XP", XP)):
            with self.subTest(ticker=ticker):
                required = {cusip: {"name": name, "class": "COMMON STOCK"}}
                later = set()
                with patch.object(p, "request", side_effect=[[{}], [{"data": [row]}]]):
                    self.assertEqual(p.resolve([cusip], required, {cusip: ticker}, later), {cusip: ticker})
                self.assertEqual(later, {cusip})

    def test_only_the_a_tail_is_dropped(self):
        required = {"G61188127": {"name": "LIBERTY GLOBAL LTD", "class": "COMMON STOCK"}}
        for tail in ("B", "C"):
            row = {**LBTY, "name": f"LIBERTY GLOBAL LTD-{tail}"}
            with patch.object(p, "request", side_effect=[[{}], [{"data": [row]}]]), patch("builtins.print"):
                self.assertEqual(p.resolve(list(required), required, {"G61188127": "LBTYA"}), {})

    def test_a_warrant_does_not_count_as_a_second_share_class_but_two_commons_do(self):
        row = {**TORM, "name": "RICE ACQUISITION CORP 3-A", "ticker": "KRSP"}
        required = {"G7553X106": {"name": "RICE ACQUISITION CORP 3", "class": "COMMON STOCK"},
                    "G7553X114": {"name": "RICE ACQUISITION CORP 3", "class": "WARRANT"}}
        known = {c: "KRSP" for c in required}
        with patch.object(p, "request", side_effect=[[{}, {}], [{"data": [row]}]]):
            self.assertEqual(p.resolve(list(required), required, known), {"G7553X106": "KRSP"})
        # 리버티 라틴아메리카: 같은 회사의 보통주 두 종류(A·C) — 어느 쪽인지 못 가린다.
        both = {"G9001E102": {"name": "LIBERTY LATIN AMERICA LTD", "class": "COMMON STOCK"},
                "G9001E128": {"name": "LIBERTY LATIN AMERICA LTD", "class": "COMMON STOCK"}}
        with patch.object(p, "request", return_value=[{}, {}]) as req:
            self.assertEqual(p.resolve(list(both), both, {c: "LILA" for c in both}), {})
            self.assertEqual(req.call_count, 1)

    def test_abbreviated_truncated_and_com_shs_names_from_baupost(self):
        # 러너 원본 그대로(2026-09-28, Update Titans Prices #16).
        ncl = {"figi": "BBG000BSRN78", "name": "NORWEGIAN CRUISE LINE HOLDIN", "ticker": "NCLH", "exchCode": "US",
               "compositeFIGI": "BBG000BSRN78", "securityType": "Common Stock", "marketSector": "Equity",
               "shareClassFIGI": "BBG001SCKPS2", "securityType2": "Common Stock", "securityDescription": "NCLH"}
        axta = {"figi": "BBG0060CPLJ5", "name": "AXALTA COATING SYSTEMS LTD", "ticker": "AXTA", "exchCode": "US",
                "compositeFIGI": "BBG0060CPLJ5", "securityType": "Common Stock", "marketSector": "Equity",
                "shareClassFIGI": "BBG0060CPLK3", "securityType2": "Common Stock", "securityDescription": "AXTA"}
        # 허벌라이프는 아직 원본을 못 봤다 — 옛 규칙이 'COM SHS' 에서 묻지도 않았다.
        # 그래서 여기서는 종류 칸이 통과하는지만 본다(이름은 가장 흔한 모양).
        hlf = {**axta, "name": "HERBALIFE LTD", "ticker": "HLF", "shareClassFIGI": "H"}
        for cusip, name, cls, ticker, row in (("G66721104", "NORWEGIAN CRUISE LINE HLDGS", "SHS", "NCLH", ncl),
                                              ("G0750C108", "AXALTA COATING SYS LTD", "COM", "AXTA", axta),
                                              ("G4412G101", "HERBALIFE LTD", "COM SHS", "HLF", hlf)):
            with self.subTest(ticker=ticker):
                required = {cusip: {"name": name, "class": cls}}
                later = set()
                with patch.object(p, "request", side_effect=[[{}], [{"data": [row]}]]):
                    self.assertEqual(p.resolve([cusip], required, {cusip: ticker}, later), {cusip: ticker})
                self.assertEqual(later, {cusip})

    def test_duquesne_names_cut_at_28_and_class_words_after_the_letter(self):
        # 러너 원본 그대로(2026-09-28, Update Titans Prices #20). 공시 이름이 28글자에서 잘렸다.
        stx = {"figi": "BBG0113JGQF0", "name": "SEAGATE TECHNOLOGY HOLDINGS", "ticker": "STX", "exchCode": "US",
               "compositeFIGI": "BBG0113JGQF0", "securityType": "Common Stock", "marketSector": "Equity",
               "shareClassFIGI": "BBG0113JGQG9", "securityType2": "Common Stock", "securityDescription": "STX"}
        required = {"G7997R103": {"name": "Seagate Technology Hldngs Pl", "class": "ORD SHS"}}
        later = set()
        with patch.object(p, "request", side_effect=[[{}], [{"data": [stx]}]]):
            self.assertEqual(p.resolve(list(required), required, {"G7997R103": "STX"}, later), {"G7997R103": "STX"})
        self.assertEqual(later, {"G7997R103"})
        # 잘리지 않은 공시 이름은 끝 낱말이 달라도 봐주지 않는다.
        self.assertFalse(p.same_issuer("SEAGATE TECHNOLOGY HOLDINGS", "SEAGATE TECHNOLOGY MOTORS"))
        # 종류 글자 뒤에 주식 낱말이 오는 공시 — 이름 검색으로 간다.
        for cls in ("CL A COM", "CL A ORD SHS", "CL A SHS"):
            self.assertEqual(p.CLASS_LETTER.fullmatch(cls).group(1), "A")
        self.assertIsNone(p.CLASS_LETTER.fullmatch("CL A PFD"))
        # `N.V.` 는 회사 형태 — 한 글자씩 끊긴 채로 남으면 JBS 가 다른 회사가 된다.
        share = {"name": "JBS NV-A", "ticker": "JBS", "exchCode": "US", "securityType": "Common Stock",
                 "marketSector": "Equity", "shareClassFIGI": "J"}
        req = {"N4732M103": {"name": "Jbs N.V.", "class": "CL A SHS"}}
        with patch.object(p, "request", side_effect=[[{}], {"data": [share]}]):
            self.assertEqual(p.resolve(list(req), req, {}), {"N4732M103": "JBS"})

    def test_a_us_cusip_without_one_ticker_prints_the_raw_answer(self):
        with patch.object(p, "request", return_value=[{"warning": "No identifier found."}]), \
                patch("builtins.print") as out:
            self.assertEqual(p.resolve(["881624209"], {"881624209": {"name": "TEVA", "class": "SPONSORED ADS"}}, {}), {})
        self.assertIn("raw", " ".join(str(c) for c in out.call_args_list))

    def test_too_many_requests_waits_a_minute_not_five_seconds(self):
        import io, urllib.error
        def busy(retry_after=None):
            hdrs = {"Retry-After": retry_after} if retry_after else {}
            return urllib.error.HTTPError("https://api.openfigi.com/v3/search", 429, "Too Many Requests", hdrs, io.BytesIO())
        for hdr, wait in ((None, 60), ("7", 7)):
            with self.subTest(retry_after=hdr):
                ok = io.BytesIO(b'{"data": []}')
                with patch.object(p.urllib.request, "urlopen", side_effect=[busy(hdr), ok]), \
                        patch.object(p.time, "sleep") as nap:
                    self.assertEqual(p.request("https://api.openfigi.com/v3/search", {}), {"data": []})
                nap.assert_called_once_with(wait)

    def test_loose_name_rules_still_refuse_other_companies(self):
        self.assertFalse(p.same_issuer("NORWEGIAN AIR SHUTTLE ASA", "NORWEGIAN CRUISE LINE HLDGS"))
        self.assertFalse(p.same_issuer("AXALTA COATING SYSTEMS LTD", "AXON ENTERPRISE INC"))
        # 짧은 앞부분(2글자 이하)은 줄임말로 안 받는다.
        self.assertFalse(p.same_issuer("AB INDUSTRIES", "ABC INDUSTRIES"))
        # 28글자 미만이면 잘린 것이 아니다 — 끝 낱말이 달라도 봐주지 않는다.
        self.assertFalse(p.same_issuer("NORWEGIAN CRUISE LINE X", "NORWEGIAN CRUISE LINE HLDGS"))
        # 종류가 적힌 줄(CL A 등)은 로고용 옛 티커로 붙이지 않는다 — 에이온·리버티 C주.
        for cls in ("SHS CL A", "COM CL C"):
            req = {"G0403H108": {"name": "AON PLC", "class": cls}}
            with patch.object(p, "request", return_value=[{}]), patch("builtins.print"):
                self.assertEqual(p.resolve(list(req), req, {"G0403H108": "AON"}), {})

    def test_class_letter_lines_pick_the_matching_class_from_a_name_search(self):
        def share(name, ticker):
            return {"name": name, "ticker": ticker, "exchCode": "US", "securityType": "Common Stock",
                    "marketSector": "Equity", "shareClassFIGI": ticker}
        liberty = {"data": [share("LIBERTY GLOBAL LTD-A", "LBTYA"), share("LIBERTY GLOBAL LTD-B", "LBTYB"),
                            share("LIBERTY GLOBAL LTD-C", "LBTYK"),
                            share("LIBERTY LATIN AMERICA LTD-C", "LILAK"),
                            {**share("LIBERTY GLOBAL LTD-C", "LBTYK"), "exchCode": "LN"}]}
        req = {"G61188127": {"name": "LIBERTY GLOBAL LTD", "class": "COM CL C"}}
        later = set()
        with patch.object(p, "request", side_effect=[[{}], liberty]):
            # 로고 표에 적힌 LBTYA(A주)가 아니라 C주를 고른다.
            self.assertEqual(p.resolve(list(req), req, {"G61188127": "LBTYA"}, later), {"G61188127": "LBTYK"})
        self.assertEqual(later, {"G61188127"})
        # 같은 글자가 둘이거나(모호) 없으면 안 붙인다.
        twice = {"data": liberty["data"] + [share("LIBERTY GLOBAL LTD-C", "LBTYC")]}
        for found in (twice, {"data": liberty["data"][:2]}, {"data": []}):
            with patch.object(p, "request", side_effect=[[{}], found]), patch("builtins.print"):
                self.assertEqual(p.resolve(list(req), req, {}), {})
        # 종류 꼬리 없는 이름: 그 회사 미국 보통주가 하나뿐이고 공시가 A주일 때만.
        aon = {"G0403H108": {"name": "AON PLC", "class": "SHS CL A"}}
        with patch.object(p, "request", side_effect=[[{}], {"data": [share("AON PLC", "AON")]}]):
            self.assertEqual(p.resolve(list(aon), aon, {}), {"G0403H108": "AON"})
        aon_c = {"G0403H108": {"name": "AON PLC", "class": "SHS CL C"}}
        with patch.object(p, "request", side_effect=[[{}], {"data": [share("AON PLC", "AON")]}]), patch("builtins.print"):
            self.assertEqual(p.resolve(list(aon_c), aon_c, {}), {})
        # 이름 검색이 통신 장애면 조용히 넘어가지 않는다(짝 없음이 아니라 고장).
        with patch.object(p, "request", side_effect=[[{}], ValueError("offline")]):
            with self.assertRaises(ValueError):
                p.resolve(list(aon), aon, {})

    def test_a_failed_class_search_is_an_outage_for_that_line_only(self):
        required = {"G0403H108": {"name": "AON PLC", "class": "SHS CL A"},
                    "G66721104": {"name": "NORWEGIAN CRUISE LINE HLDGS", "class": "SHS"}}
        ncl = {"name": "NORWEGIAN CRUISE LINE HOLDIN", "ticker": "NCLH", "exchCode": "US",
               "securityType": "Common Stock", "marketSector": "Equity", "shareClassFIGI": "N"}
        now = dt.datetime(2026, 9, 18, 1, tzinfo=p.UTC)
        with patch.object(p, "request", side_effect=[[{}, {}], [{"data": [ncl]}], ValueError("429"),
                                                     chart(symbol="NCLH")]), \
                patch.object(p.time, "sleep"), patch("builtins.print"):
            result, errors = p.collect(required, {}, now, known={"G66721104": "NCLH"},
                                       quarter_marks={"G66721104": ("2026-09-17", 101)})
        # 노르웨이지언은 그대로 붙고, 에이온은 '짝 없음'이 아니라 고장(빨간불)으로 남는다.
        self.assertEqual(result["series"]["G66721104"]["ticker"], "NCLH")
        self.assertEqual((len(errors), result.get("unpriced")), (1, None))

    def test_quarter_end_mark_undoes_later_splits(self):
        self.assertTrue(p.mark_matches([("2026-06-29", 49), ("2026-06-30", 50)], {"2026-08-01": "2:1"}, ("2026-06-30", 100)))
        self.assertFalse(p.mark_matches([("2026-06-30", 50)], {}, ("2026-06-30", 100)))
        self.assertFalse(p.mark_matches([("2026-06-30", 102.1)], {}, ("2026-06-30", 100)))
        self.assertTrue(p.mark_matches([("2026-06-30", 101.9)], {}, ("2026-06-30", 100)))
        # 러너가 찍은 토름 숫자 그대로 — 코펜하겐 종가를 달러로 바꾼 공시 (+1.06%)
        self.assertTrue(p.mark_matches([("2026-06-30", 26.06)], {}, ("2026-06-30", 25.7877)))
        # 분기말 앞뒤로 종가가 없으면 잴 수 없다 — 못 잰 것은 맞지 않은 것이다.
        self.assertFalse(p.mark_matches([("2026-09-17", 100)], {}, ("2026-06-30", 100)))
        self.assertFalse(p.mark_matches([("2026-06-30", 100)], {}, ("", 0)))

    def run_torm(self, mark):
        required = {"G89479102": {"name": "TORM PLC", "class": "COMMON STOCK"}}
        with patch.object(p, "request", side_effect=[[{}], [{"data": [TORM]}], chart(symbol="TRMD")]), \
                patch.object(p.time, "sleep"):
            return p.collect(required, {}, dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC),
                             known={"G89479102": "TRMD"}, quarter_marks={"G89479102": mark})

    def test_a_name_matched_ticker_is_kept_only_when_its_close_matches_the_filing(self):
        result, errors = self.run_torm(("2026-09-17", 101))
        self.assertEqual((errors, result["series"]["G89479102"]["ticker"]), ([], "TRMD"))
        self.assertNotIn("unpriced", result)
        result, errors = self.run_torm(("2026-09-17", 95))
        self.assertEqual((errors, result["series"]), ([], {}))
        # 얼마나 어긋났는지를 숫자로 남긴다 — 이유 없이 '안 맞음'만 있으면 판단을 못 한다.
        self.assertIn("close 101.0000 on 2026-09-17 vs filing 95.0000 for 2026-09-17 (+6.32%)",
                      result["unpriced"]["G89479102"]["reason"])

    def test_no_match_is_a_known_state_but_an_outage_is_not(self):
        required = {"81761L102": {"name": "SERVICE PROPERTIES TRUST", "class": "COMMON STOCK"}}
        now = dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC)
        with patch.object(p, "request", return_value=[{"warning": "No identifier found."}]), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, {}, now)
        self.assertEqual((errors, list(result["unpriced"])), ([], ["81761L102"]))
        with patch.object(p, "request", side_effect=ValueError("offline")), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, {}, now)
        self.assertEqual((len(errors), result.get("unpriced")), (2, None))

    def test_price_source_404_is_known_only_for_a_ticker_never_priced(self):
        gone = p.urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        required = {"8676EP108": {"name": "SUNOPTA INC", "class": "COMMON STOCK"}}
        now = dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC)
        mapping = [{"data": [{"ticker": "STKL", "marketSector": "Equity", "exchCode": "US"}]}]
        with patch.object(p, "request", side_effect=[mapping, gone]) as req, patch.object(p.time, "sleep"):
            result, errors = p.collect(required, {}, now)
        self.assertEqual((errors, list(result["unpriced"])), ([], ["8676EP108"]))
        old = {"series": {"8676EP108": {"ticker": "STKL", "values": [["2026-09-17", 1]], "splits": {}}}}
        # 평일(금) — 이미 티커가 있으니 짝을 다시 묻지 않고 종가만 받는다.
        with patch.object(p, "request", side_effect=gone), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, old, dt.datetime(2026, 9, 18, 1, tzinfo=p.UTC))
        self.assertEqual((len(errors), result.get("unpriced")), (1, None))
        self.assertEqual(result["series"], old["series"])

    def test_an_empty_chart_is_the_same_answer_as_a_404(self):
        # 2026-11-03 STKL — 4주 동안 404 이던 기호에 야후가 보낸 원문 그대로(러너 정찰).
        empty = json.loads(STKL_EMPTY)
        now = dt.datetime(2026, 11, 3, 10, tzinfo=p.UTC)
        with self.assertRaises(p.EmptyChart):
            p.parse_chart(empty, "STKL", now)
        required = {"8676EP108": {"name": "SUNOPTA INC", "class": "COMMON STOCK"}}
        mapping = [{"data": [{"ticker": "STKL", "marketSector": "Equity", "exchCode": "US"}]}]
        with patch.object(p, "request", side_effect=[mapping, empty]), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, {}, now)
        self.assertEqual(errors, [])
        self.assertEqual(result["unpriced"]["8676EP108"],
                         {"ticker": "STKL", "reason": "price source does not know STKL"})
        # 받아 둔 종가가 있던 티커가 비어 오면 알려진 상태가 아니라 고장이다.
        old = {"series": {"8676EP108": {"ticker": "STKL", "values": [["2026-10-30", 1]], "splits": {}}}}
        with patch.object(p, "request", return_value=empty), patch.object(p.time, "sleep"):
            result, errors = p.collect(required, old, now)
        self.assertEqual((len(errors), result.get("unpriced")), (1, None))
        self.assertEqual(result["series"], old["series"])

    def test_a_mismatch_says_what_came_back(self):
        with self.assertRaises(ValueError) as caught:
            p.parse_chart(chart(currency="CAD", symbol="SOY.TO"), "STKL", dt.datetime(2026, 9, 19, 1, tzinfo=p.UTC))
        self.assertIn("got symbol 'SOY.TO', currency 'CAD'", str(caught.exception))
        self.assertNotIsInstance(caught.exception, p.EmptyChart)

    def test_a_new_unpriced_holding_turns_the_run_red_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, folder = Path(tmp)/"prices.json", Path(tmp)/"prices"
            book = {"quarters": [{"period": "2026-06-30", "holdings": [
                {"cusip": "123456100", "name": "A", "shares": 1, "value": 1}]}]}
            inv = type("Inv", (), {"slug": "x", "output": out})()
            got = ({"method": "split-adjusted-close", "series": {},
                    "unpriced": {"123456100": {"ticker": "", "reason": "exact CUSIP mapping unavailable"}}}, [])
            def run():
                with patch.object(p.registry, "load", return_value=[inv]), \
                        patch.object(p, "books", return_value=[book]), patch.object(p, "OUT", out), \
                        patch.object(p, "PER", folder), patch.object(p, "collect", return_value=got), \
                        patch.object(p.sys, "argv", ["fetch_prices.py"]), patch("builtins.print"):
                    p.main()
            with self.assertRaises(SystemExit):
                run()
            self.assertIn("123456100", json.loads(out.read_text())["unpriced"])
            run()   # 다음 날: 같은 종목이면 초록불


# STKL(SunOpta) — 2026-11-03 러너 정찰 원문 그대로(probe-splits 41614200482, 1d).
STKL_EMPTY = ('{"chart":{"result":[{"meta":{"currency":null,"symbol":"STKL","exchangeName":"NMS",'
              '"fullExchangeName":"NasdaqGS","instrumentType":"EQUITY","firstTradeDate":null,'
              '"regularMarketTime":null,"hasPrePostMarketData":true,"gmtoffset":-18000,"timezone":"EST",'
              '"exchangeTimezoneName":"America/New_York","fulldayChange":0.0,"fulldayChangePercent":0.0,'
              '"priceHint":2,"currentTradingPeriod":{"pre":{"timezone":"EST","end":1793716200,'
              '"start":1793696400,"gmtoffset":-18000},"regular":{"timezone":"EST","end":1793739600,'
              '"start":1793716200,"gmtoffset":-18000},"post":{"timezone":"EST","end":1793754000,'
              '"start":1793739600,"gmtoffset":-18000}},"dataGranularity":"1d","range":"",'
              '"validRanges":["1d","5d"]},"indicators":{"quote":[{}],"adjclose":[{}]}}],"error":null}}')


# ROKU — 2026-11-14 토요일 확인에서 걸렸다. 정찰 43700981942 가 받은 원문 그대로(1mo, 1,412바이트):
# `regularMarketTime` 이 11-06 16:00(뉴욕)이고 같은 날 OpenFIGI 도 그 번호를 몰랐다 — 거래가 멈춘 종목.
ROKU_STOPPED = ('{"chart":{"result":[{"meta":{"currency":"USD","symbol":"ROKU","exchangeName":"NMS","fullExchange'
                'Name":"NasdaqGS","instrumentType":"EQUITY","firstTradeDate":1506605400,"regularMarketTime":17939'
                '98800,"hasPrePostMarketData":true,"gmtoffset":-18000,"timezone":"EST","exchangeTimezoneName":"Am'
                'erica/New_York","regularMarketPrice":160.52,"regularMarketChangePercent":0.094,"fulldayPrice":16'
                '0.52,"fulldayChange":0.0,"fulldayChangePercent":0.0,"fiftyTwoWeekHigh":163.57,"fiftyTwoWeekLow":'
                '78.53,"regularMarketDayHigh":162.265,"regularMarketDayLow":158.82,"regularMarketVolume":11521849'
                ',"longName":"Roku, Inc.","shortName":"Roku, Inc.","chartPreviousClose":155.54,"priceHint":2,"cur'
                'rentTradingPeriod":{"pre":{"timezone":"EST","start":1794560400,"end":1794580200,"gmtoffset":-180'
                '00},"regular":{"timezone":"EST","start":1794580200,"end":1794603600,"gmtoffset":-18000},"post":{'
                '"timezone":"EST","start":1794603600,"end":1794618000,"gmtoffset":-18000}},"dataGranularity":"1mo'
                '","range":"","validRanges":["1d","5d","1mo","3mo","6mo","1y","2y","5y","10y","ytd","max"]},"time'
                'stamp":[1793505600,1793998800],"indicators":{"quote":[{"open":[157.44000244140625,160.3699951171'
                '875],"close":[160.52000427246094,160.52000427246094],"high":[163.57000732421875,162.264999389648'
                '44],"low":[154.22999572753906,158.82000732421875],"volume":[27982700,11521849]}],"adjclose":[{"a'
                'djclose":[160.52000427246094,160.52000427246094]}]}}],"error":null}}')
# TATT — 실제 저장 종가(나스닥). ARK 9월 공시는 주당 36.2779 로 매겼다(9-30 종가 대비 −3.41%).
TATT_CLOSES = [("2026-09-24", 37.39), ("2026-09-25", 37.57), ("2026-09-28", 35.64), ("2026-09-29", 35.42),
               ("2026-09-30", 35.04), ("2026-10-01", 34.83), ("2026-10-02", 35.19)]
TATT_MARK = ("2026-09-30", 36.2779)


# ENLV — 야후가 2026-10-27 1:16 병합을 기록해 놓고 그 앞 종가는 안 고쳐 보냈다.
# 아래 '맞는 값'은 야후가 10-27 에 처음 보낸 그대로(저장소 이력 1ee8e1e)이고,
# '안 고친 값'은 10-23 까지를 16으로 나눈 것 — 6월 30일이 8.2485 가 되어
# 토요일 대조가 0.0344 로 걸린 바로 그 모양이다(2026-10-31 알림).
ENLV_OK = [("2026-06-29", 139.2), ("2026-06-30", 131.976), ("2026-07-01", 129.984), ("2026-07-08", 115.32),
           ("2026-07-09", 118.4), ("2026-07-10", 109.76), ("2026-07-28", 35.84), ("2026-09-01", 20.48),
           ("2026-10-01", 6.7632), ("2026-10-15", 3.5872), ("2026-10-16", 3.28), ("2026-10-19", 3.3184),
           ("2026-10-20", 3.5792), ("2026-10-21", 3.2352), ("2026-10-22", 3.1872), ("2026-10-23", 2.7744),
           ("2026-10-26", 2.5648), ("2026-10-28", 2.61), ("2026-10-29", 2.54), ("2026-10-30", 2.5)]
ENLV_RAW = [(d, round(c/16, 4)) if d <= "2026-10-23" else (d, c) for d, c in ENLV_OK]
ENLV_SPLITS = (("2026-07-09", 1.0, 15.0), ("2026-10-27", 1.0, 16.0))
ENLV_EVENTS = {"2026-07-09": "1.0:15.0", "2026-10-27": "1.0:16.0"}


def bars(symbol, rows, splits=()):
    stamp = lambda d: int(dt.datetime.fromisoformat(d+"T13:30:00+00:00").timestamp())
    return {"chart": {"result": [{"meta": {"currency": "USD", "symbol": symbol},
        "timestamp": [stamp(d) for d, _ in rows], "indicators": {"quote": [{"close": [c for _, c in rows]}]},
        "events": {"splits": {str(i): {"date": stamp(d), "numerator": n, "denominator": m}
                              for i, (d, n, m) in enumerate(splits)}}}], "error": None}}


def close_to(test, got, want):
    test.assertEqual([d for d, _ in got], [d for d, _ in want])
    for (day, a), (_, b) in zip(got, want):
        test.assertAlmostEqual(a/b, 1, places=4, msg=day)


class SplitBasisTests(unittest.TestCase):
    def test_history_left_unadjusted_for_a_big_split_is_brought_onto_one_basis(self):
        got, notes = p.align_splits(ENLV_RAW, ENLV_EVENTS)
        close_to(self, got, ENLV_OK)
        self.assertEqual(len(notes), 1)
        self.assertIn("2026-10-27 1.0:16.0", notes[0])
        # 고친 뒤에는 분기말 대조가 공시(0.5499)와 맞는다. 고치기 전 값이 알림의 0.0344 다.
        self.assertAlmostEqual(p.mark_close(ENLV_RAW, ENLV_EVENTS, ("2026-06-30", 0.5499))[1], 0.0344, places=4)
        self.assertTrue(p.mark_matches(got, ENLV_EVENTS, ("2026-06-30", 0.5499)))

    def test_consistent_history_islands_and_small_splits_are_left_alone(self):
        self.assertEqual(p.align_splits(ENLV_OK, ENLV_EVENTS), (ENLV_OK, []))
        # SKE 야후 원본 그대로 — 2017-10-20~24 사흘만 10분의 1. 그 앞을 10배로 키우면 안 된다.
        ske = [("2017-10-18", 1.88), ("2017-10-19", 1.8), ("2017-10-20", 0.18), ("2017-10-23", 0.18),
               ("2017-10-24", 0.18), ("2017-10-25", 1.704), ("2017-10-26", 1.704)]
        self.assertEqual(p.align_splits(ske, {"2017-10-20": "1.0:10.0"}), (ske, []))
        # 2:1 은 하루 −50% 가 실제로 있을 수 있어 맞추지 않는다.
        halved = [("2026-09-16", 100), ("2026-09-17", 50.5)]
        self.assertEqual(p.align_splits(halved, {"2026-09-17": "2:1"}), (halved, []))

    def test_a_weekday_window_on_another_basis_is_not_merged(self):
        self.assertIsNone(p.basis_shift(ENLV_OK, [("2026-10-28", 2.62), ("2026-10-29", 2.55)]))
        self.assertEqual(p.basis_shift(ENLV_OK, [("2026-10-16", 0.205)]), ("2026-10-16", 3.28, 0.205))

    def test_saturday_check_passes_when_yahoo_forgot_to_adjust_the_history(self):
        required = {"M4130Y106": {"name": "Enlivex Ltd", "class": "Common Stock"}}
        def resolve(cusips, required, known, unverified=None, outage=None):
            unverified.add("M4130Y106")     # 이름으로 붙인 해외 종목 — 공시 가격과 대조를 거친다
            return {"M4130Y106": "ENLV"}
        with patch.object(p, "resolve", side_effect=resolve), \
                patch.object(p, "request", return_value=bars("ENLV", ENLV_RAW, ENLV_SPLITS)), \
                patch.object(p.time, "sleep"), patch("builtins.print"):
            result, errors = p.collect(required, {}, dt.datetime(2026, 10, 31, 8, 30, tzinfo=p.UTC),
                                       quarter_marks={"M4130Y106": ("2026-06-30", 0.5499)})
        self.assertEqual((errors, result.get("unpriced")), ([], None))
        close_to(self, result["series"]["M4130Y106"]["values"], ENLV_OK)

    def test_a_weekday_run_heals_a_window_saved_on_the_old_basis(self):
        # 10-28 평일 갱신이 열흘을 덮은 저장본 그대로 — 10-16~23 만 병합 전 값이다.
        broken = [[d, c/16 if "2026-10-16" <= d <= "2026-10-23" else c] for d, c in ENLV_OK if d <= "2026-10-29"]
        old = {"series": {"M4130Y106": {"ticker": "ENLV", "values": broken, "splits": ENLV_EVENTS,
                                        "splitsFrom": "2011-09-22"}}}
        window = [(d, c) for d, c in ENLV_RAW if d >= "2026-10-19"]
        replies = [bars("ENLV", window, ENLV_SPLITS[1:]), bars("ENLV", ENLV_RAW, ENLV_SPLITS)]
        with patch.object(p, "request", side_effect=replies) as req, patch.object(p.time, "sleep"), \
                patch("builtins.print"):
            result, errors = p.collect({"M4130Y106": {"name": "Enlivex Ltd", "class": "Common Stock"}}, old,
                                       dt.datetime(2026, 11, 2, 22, tzinfo=p.UTC))
        self.assertEqual(errors, [])
        self.assertEqual(req.call_count, 2)     # 열흘이 기준이 달라 전체를 다시 받았다
        close_to(self, result["series"]["M4130Y106"]["values"], ENLV_OK)


class StoppedAndSettledTests(unittest.TestCase):
    ROKU = {"77543R102": {"name": "Roku Inc", "class": "COM CL A"}}
    KEPT = [["2026-11-05", 160.37], ["2026-11-06", 160.52], ["2026-11-09", 160.52]]

    def test_a_stopped_listing_is_a_known_state_and_keeps_its_closes(self):
        stopped = json.loads(ROKU_STOPPED)
        self.assertEqual(len(ROKU_STOPPED), 1412)
        tuesday = dt.datetime(2026, 11, 17, 10, tzinfo=p.UTC)
        with self.assertRaises(p.Halted) as caught:
            p.parse_chart(stopped, "ROKU", tuesday)
        self.assertEqual(caught.exception.since, "2026-11-06")
        old = {"series": {"77543R102": {"ticker": "ROKU", "values": self.KEPT, "splits": {}}}}
        with patch.object(p, "request", return_value=stopped), patch.object(p.time, "sleep"):
            result, errors = p.collect(self.ROKU, old, tuesday)
        self.assertEqual(errors, [])
        self.assertEqual(result["unpriced"]["77543R102"],
                         {"ticker": "ROKU", "reason": "price source shows no trade since 2026-11-06"})
        self.assertEqual(result["series"], old["series"])     # 마지막 거래일까지의 종가는 그대로 둔다
        # 같은 응답이 거래 중인 날짜에 오면(11-06 직후) 멈춘 것이 아니다 — 그대로 받는다.
        values, _ = p.parse_chart(stopped, "ROKU", dt.datetime(2026, 11, 9, 10, tzinfo=p.UTC))
        self.assertEqual(values[-1], ("2026-11-06", 160.52))

    def test_a_trading_listing_with_stale_closes_is_still_an_error(self):
        # 시세 쪽이 지금도 거래 중이라고 적는데 종가만 빈다(2026-10 ET) — 자료 고장, 매번 빨간불.
        now = dt.datetime(2026, 11, 17, 10, tzinfo=p.UTC)
        stale = bars("ET", [("2026-11-05", 20.4), ("2026-11-06", 20.5)])
        stale["chart"]["result"][0]["meta"]["regularMarketTime"] = int((now-dt.timedelta(days=1)).timestamp())
        old = {"series": {"29273V100": {"ticker": "ET", "values": [["2026-11-06", 20.5]], "splits": {}}}}
        with patch.object(p, "request", return_value=stale), patch.object(p.time, "sleep"):
            result, errors = p.collect({"29273V100": {"name": "Energy Transfer", "class": "COM"}}, old, now)
        self.assertEqual(len(errors), 1)
        self.assertIn("more than seven days old", errors[0])
        self.assertIsNone(result.get("unpriced"))

    def run_tatt(self, saved, mark):
        required = {"M8740S227": {"name": "TAT Technologies Ltd", "class": "ORD SHS"}}
        def resolve(cusips, required, known, unverified=None, outage=None):
            unverified.add("M8740S227")     # 이름으로 붙인 해외 종목 — 토요일마다 공시 가격과 대조한다
            return {"M8740S227": "TATT"}
        old = {"series": {"M8740S227": {"ticker": "TATT", "values": [list(x) for x in TATT_CLOSES],
                                        "splits": {}, "splitsFrom": "2011-09-22"}}} if saved else {}
        with patch.object(p, "resolve", side_effect=resolve), \
                patch.object(p, "request", return_value=bars("TATT", TATT_CLOSES)), \
                patch.object(p.time, "sleep"), patch("builtins.print") as said:
            result, errors = p.collect(required, old, dt.datetime(2026, 10, 3, 9, tzinfo=p.UTC),
                                       quarter_marks={"M8740S227": mark})
        return result, errors, " ".join(str(c.args[0]) for c in said.call_args_list if c.args)

    def test_a_ticker_already_priced_is_rechecked_against_a_wider_rule(self):
        result, errors, said = self.run_tatt(True, TATT_MARK)
        self.assertEqual((errors, result.get("unpriced")), ([], None))
        self.assertIn("-3.41%", said)       # 넘어가도 얼마나 어긋났는지는 기록에 남긴다
        # 처음 붙이는 짝이면 2% 그대로 — 정체를 가리는 자는 느슨해지지 않았다.
        result, errors, _ = self.run_tatt(False, TATT_MARK)
        self.assertEqual(errors, [])
        self.assertIn("(-3.41%)", result["unpriced"]["M8740S227"]["reason"])
        # 이미 받아 온 짝이라도 자료가 망가진 만큼 어긋나면(ENLV 병합 −93.75%) 그대로 걸린다.
        result, errors, _ = self.run_tatt(True, ("2026-09-30", 35.04*16))
        self.assertEqual(errors, [])
        self.assertIn("M8740S227", result["unpriced"])

    def test_the_alert_says_what_the_screen_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, folder = Path(tmp)/"prices.json", Path(tmp)/"prices"
            book = {"quarters": [{"period": "2026-09-30", "holdings": [
                {"cusip": "77543R102", "name": "Roku Inc", "shares": 1, "value": 1},
                {"cusip": "8676EP108", "name": "SunOpta", "shares": 1, "value": 1}]}]}
            saved, note = Path(tmp)/"ark.json", Path(tmp)/"stopped-alert.txt"
            saved.write_text("{}")      # 공시책이 있는 투자자 — 없으면 '방금 등록한 투자자' 로 건너뛴다
            inv = type("Inv", (), {"slug": "x", "output": saved, "name": {"en": "ARK", "ko": "ARK 인베스트"}})()
            got = ({"method": "split-adjusted-close",
                    "series": {"77543R102": {"ticker": "ROKU", "values": self.KEPT, "splits": {}}},
                    "unpriced": {"77543R102": {"ticker": "ROKU", "reason": "price source shows no trade since 2026-11-06"},
                                 "8676EP108": {"ticker": "STKL", "reason": "price source does not know STKL"}}}, [])
            with patch.object(p.registry, "load", return_value=[inv]), \
                    patch.object(p, "books", return_value=[book]), patch.object(p, "OUT", out), \
                    patch.object(p, "PER", folder), patch.object(p, "collect", return_value=got), \
                    patch.object(p, "STOPPED_ALERT", note), \
                    patch.object(p.sys, "argv", ["fetch_prices.py"]), patch("builtins.print"):
                with self.assertRaises(SystemExit) as caught:
                    p.main()
            notice = note.read_text(encoding="utf-8")
        text = str(caught.exception.code)
        self.assertEqual(text, "8676EP108 STKL: price source does not know STKL — 처음 봄, 이 줄은 분기말 가격으로만 그립니다")
        # 같은 날 멈춘 종목이 있어도 오류 글과 섞지 않는다.
        self.assertIn("Roku Inc (ROKU) — ARK 인베스트 보유", notice)
        self.assertIn("마지막 거래 2026-11-06", notice)
        self.assertIn("받아 둔 종가(마지막 2026-11-09)까지", notice)
        self.assertNotIn("STKL", notice)


# 거래가 멈춘 종목의 야후 원문 그대로 — 러너 정찰 47577599993(PSNL) · 50469485369(IRDM·BTAIQ) ·
# 51023311842(BTAIQ, 사흘 뒤). 마지막 거래 뒤로 일봉이 한두 개만 온다.
STOPPED_RAW = json.loads((Path(__file__).parent/"fixtures/stopped-listings.json").read_text(encoding="utf-8"))


def raw(key):
    return json.loads(STOPPED_RAW[key])


def traded_on(payload, day):
    at = dt.datetime.combine(dt.date.fromisoformat(day), dt.time(16), p.NY)
    payload["chart"]["result"][0]["meta"]["regularMarketTime"] = int(at.timestamp())
    return payload


class StoppedNoticeTests(unittest.TestCase):
    """인수·상장 폐지로 거래가 멈춘 종목은 오류가 아니라 안내 한 번이다(2026-12-26)."""
    IRDM, BTAIQ = "46269C102", "09075P204"
    SAVED = {IRDM: {"ticker": "IRDM", "values": [["2026-12-16", 48.46], ["2026-12-17", 48.46]],
                    "splits": {}, "splitsFrom": "2011-09-22"},
             BTAIQ: {"ticker": "BTAIQ", "values": [["2026-12-16", .005], ["2026-12-17", .004]],
                     "splits": {"2025-02-10": "1.0:16.0"}, "splitsFrom": "2011-09-21"}}

    def day(self, old, now, session, replies):
        """하루치 갱신. AAPL 은 시장의 마지막 거래일(session)까지 종가가 있는 멀쩡한 종목이다."""
        required = {c: {"name": e["ticker"], "class": "COM"} for c, e in old["series"].items()}
        asked = []
        days = [d for d, _ in old["series"]["037833100"]["values"] if d != session] + [session]
        def request(url, *_):
            symbol = url.split("/chart/")[1].split("?")[0]
            asked.append(symbol)
            return traded_on(bars("AAPL", [(d, 100.0) for d in days]), session) if symbol == "AAPL" else replies[symbol]
        with patch.object(p, "resolve", return_value={}), patch.object(p, "request", side_effect=request), \
                patch.object(p.time, "sleep"), patch("builtins.print"):
            result, errors = p.collect(required, old, now)
        return result, errors, asked

    def start(self, **more):
        return {"series": {"037833100": {"ticker": "AAPL", "values": [["2026-12-17", 100.0]], "splits": {},
                                         "splitsFrom": "2011-09-22"}, **more}}

    def test_a_delisting_is_one_state_from_the_first_saturday_on(self):
        # 실제로 12-19(토)·22·23·24·25 다섯 번 빨간불이던 자리다. 같은 응답으로 다시 돈다.
        saturday = {"IRDM": raw("IRDM 2026-12-19"), "BTAIQ": raw("BTAIQ 2026-12-19")}
        later = {"IRDM": raw("IRDM 2026-12-19"), "BTAIQ": raw("BTAIQ 2026-12-22")}
        state = self.start(**self.SAVED)
        for now, session, replies in (((2026, 12, 19, 8), "2026-12-18", saturday), ((2026, 12, 22, 9), "2026-12-21", later),
                                      ((2026, 12, 23, 8), "2026-12-22", later), ((2026, 12, 24, 8), "2026-12-23", later),
                                      ((2026, 12, 25, 9), "2026-12-24", later), ((2026, 12, 26, 9), "2026-12-24", later)):
            with self.subTest(day=now[:3]):
                state, errors, asked = self.day(state, dt.datetime(*now, tzinfo=p.UTC), session, replies)
                self.assertEqual(errors, [])
                self.assertEqual({c: w["reason"] for c, w in state["unpriced"].items()},
                                 {self.IRDM: "price source shows no trade since 2026-12-16",
                                  self.BTAIQ: "price source shows no trade since 2026-12-17"})
                self.assertEqual({c: state["series"][c] for c in self.SAVED}, self.SAVED)   # 받아 둔 종가는 그대로
                self.assertEqual(sorted(asked), ["AAPL", "BTAIQ", "IRDM"])                  # 전체를 다시 받지 않는다
                self.assertEqual(state["series"]["037833100"]["values"][-1][0], session)

    def test_bars_filled_in_after_the_last_trade_do_not_hide_the_stop(self):
        # PSNL: 마지막 거래 11-30, 그런데 12-02~04 바가 같은 값으로 채워져 온다. 바 날짜로 재면
        # 시장의 마지막 거래일과 같아서 멈춘 줄 모른다.
        payload = raw("PSNL 2026-12-05")
        now = dt.datetime(2026, 12, 5, 10, 53, tzinfo=p.UTC)
        self.assertEqual(p.parse_chart(payload, "PSNL", now)[0][-1], ("2026-12-04", 15.27))
        self.assertEqual(p.last_trade(payload).isoformat(), "2026-11-30")
        old = self.start(**{"71535D106": {"ticker": "PSNL", "values": [["2026-12-02", 15.27]], "splits": {}}})
        old["series"]["037833100"]["values"] = [["2026-12-03", 100.0]]
        result, errors, _ = self.day(old, now, "2026-12-04", {"PSNL": payload})
        self.assertEqual(errors, [])
        self.assertEqual(result["unpriced"]["71535D106"]["reason"], "price source shows no trade since 2026-11-30")

    def test_a_cut_history_of_a_stock_that_still_trades_is_an_error(self):
        # 2026-10 ET 모양 — 이력은 잘렸는데 거래는 하고 있다. 자료 고장이라 매번 빨간불이다.
        now = dt.datetime(2026, 10, 10, 8, 38, tzinfo=p.UTC)
        old = {"series": {"037833100": {"ticker": "AAPL", "values": [["2026-10-08", 100.0]], "splits": {}},
                          "29273V100": {"ticker": "ET", "values": [["2011-10-03", 8.25], ["2026-10-08", 20.6]], "splits": {}}}}
        for why, first in (("starts too late", "2026-10-08"), ("unexpectedly few daily prices", "2011-10-03")):
            with self.subTest(why):
                def et(day):
                    cut = traded_on(bars("ET", [(first, 20.6), ("2026-10-09", 20.4)]), day)
                    cut["chart"]["result"][0]["meta"]["firstTradeDate"] = 1138977000        # 2006-02-03 상장
                    return {"ET": cut}
                result, errors, _ = self.day(old, now, "2026-10-09", et("2026-10-09"))
                self.assertEqual(len(errors), 1)
                self.assertIn(why, errors[0])
                self.assertIsNone(result.get("unpriced"))
                # 같은 응답이라도 시장이 열린 날 하루를 거르고 있으면 멈춘 종목이다.
                result, errors, _ = self.day(old, now, "2026-10-09", et("2026-10-08"))
                self.assertEqual(errors, [])
                self.assertIn("29273V100", result["unpriced"])

    def test_a_stopped_stock_is_priced_again_once_it_trades(self):
        old = self.start(**{self.BTAIQ: self.SAVED[self.BTAIQ]})
        old["unpriced"] = {self.BTAIQ: {"ticker": "BTAIQ", "reason": "price source shows no trade since 2026-12-17"}}
        back = traded_on(bars("BTAIQ", [("2026-12-17", .004), ("2026-12-29", .006)]), "2026-12-29")
        result, errors, _ = self.day(old, dt.datetime(2026, 12, 30, 9, tzinfo=p.UTC), "2026-12-29", {"BTAIQ": back})
        self.assertEqual((errors, result.get("unpriced")), ([], None))
        self.assertEqual(result["series"][self.BTAIQ]["values"][-1], ["2026-12-29", .006])

    def main_with(self, tmp, holdings, unpriced):
        """main() 만 돌려 (종료 글, 안내문)을 돌려준다. 저장본은 tmp 에 이어진다."""
        out, note = Path(tmp)/"prices.json", Path(tmp)/"stopped-alert.txt"
        book = {"quarters": [{"period": "2026-09-30", "holdings": [
            {"cusip": c, "name": n, "shares": 1, "value": 1} for c, n in holdings]}]}
        names = ({"en": "Oaktree", "ko": "오크트리 캐피털"}, {"en": "ARK", "ko": "ARK 인베스트"})
        invs = [type("Inv", (), {"slug": f"i{i}", "output": Path(tmp)/f"i{i}.json", "name": n})() for i, n in enumerate(names)]
        for inv in invs:
            inv.output.write_text("{}")
        series = {c: self.SAVED[c] for c, _ in holdings if c in self.SAVED}
        got = ({"method": "split-adjusted-close", "series": series, "unpriced": unpriced}, [])
        with patch.object(p.registry, "load", return_value=invs), patch.object(p, "books", return_value=[book, book]), \
                patch.object(p, "OUT", out), patch.object(p, "PER", Path(tmp)/"prices"), \
                patch.object(p, "STOPPED_ALERT", note), patch.object(p, "collect", return_value=got), \
                patch.object(p.sys, "argv", ["fetch_prices.py"]), patch("builtins.print"):
            try:
                p.main()
                code = None
            except SystemExit as exc:
                code = str(exc.code)
        return code, note.read_text(encoding="utf-8") if note.exists() else None

    def test_a_newly_stopped_stock_is_a_notice_once_and_the_run_stays_green(self):
        holdings = [(self.BTAIQ, "BIOXCEL THERAPEUTICS INC"), ("123456100", "NEW CO")]
        state = {self.BTAIQ: {"ticker": "BTAIQ", "reason": "price source shows no trade since 2026-12-17"}}
        with tempfile.TemporaryDirectory() as tmp:
            code, notice = self.main_with(tmp, holdings, state)
            self.assertIsNone(code)
            self.assertTrue(notice.startswith("고장이 아니고, 하실 일도 없습니다.\n"))
            self.assertIn("Bioxcel Therapeutics Inc (BTAIQ) — 오크트리 캐피털 · ARK 인베스트 보유", notice)
            self.assertIn("마지막 거래 2026-12-17.", notice)
            self.assertIn("받아 둔 종가(마지막 2026-12-17)까지", notice)
            # 다음 날 — 같은 종목이면 쪽지도 없다(지난 쪽지가 남아 있어도 지운다).
            self.assertEqual(self.main_with(tmp, holdings, state), (None, None))
            # 받아 둔 종가가 없는 종목은 화면이 하는 일을 다르게 적는다.
            state["123456100"] = {"ticker": "NEW", "reason": "price source shows no trade since 2026-12-18"}
            code, notice = self.main_with(tmp, holdings, state)
            self.assertIsNone(code)
            self.assertIn("New Co (NEW)", notice)
            self.assertIn("분기말 가격으로만", notice)
            self.assertNotIn("BTAIQ", notice)

    def test_too_many_stopped_at_once_is_an_error_every_day(self):
        # 시세 쪽이 통째로 낡은 날을 '하실 일 없음' 으로 안심시키면 안 된다.
        def state(n):
            return ([(f"{i:09d}", "A CO") for i in range(40)],
                    {f"{i:09d}": {"ticker": "A", "reason": "price source shows no trade since 2026-12-17"} for i in range(n)})
        with tempfile.TemporaryDirectory() as tmp:
            code, notice = self.main_with(tmp, *state(10))
            self.assertIsNone(code)
            self.assertIsNotNone(notice)
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(2):          # 저장본에 '알려진 상태' 로 남아도 다음 날 또 울린다
                code, notice = self.main_with(tmp, *state(11))
                self.assertEqual(code, "11 of 40 holdings show no recent trade: the price source itself may be stale")
                self.assertIsNone(notice)

    def test_the_workflow_sends_the_notice_apart_from_errors(self):
        root = SCRIPT.parent
        wf = (root/".github/workflows/update-prices.yml").read_text(encoding="utf-8").replace("\r\n", "\n")
        step = wf[wf.index("- name: 거래가 멈춘 종목이 새로 있으면"):wf.index("- name: 오류가 생기면 텔레그램으로")]
        self.assertIn(f"if: always() && hashFiles('{REAL_ALERT.name}') != ''", step)
        self.assertIn(f"--body-file {REAL_ALERT.name}", step)
        self.assertIn('--title "거래가 멈춘 종목 안내 (하실 일 없음)"', step)
        self.assertNotIn("오류", step.split("run: |")[1].split("# Runs after")[0])
        self.assertEqual(REAL_ALERT.parent, root)                         # hashFiles 는 저장소 루트를 본다
        self.assertIn(REAL_ALERT.name, (root/".gitignore").read_text(encoding="utf-8").split())
