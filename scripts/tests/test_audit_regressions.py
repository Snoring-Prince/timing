"""Multi-investor audit regressions. No external requests or production writes."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_13f as f
import fetch_prices as prices
import fetch_sectors as sectors
import fetch_tickers as tickers
import watch_13f as watch
from titans import registry
from test_amendments import table, cover


def setUpModule():
    # prices.main() 은 지난 쪽지를 지운다. 저장소 루트의 진짜 자리 대신 임시 폴더를 쓴다.
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    fake = patch.object(prices, 'STOPPED_ALERT', Path(folder.name)/'stopped-alert.txt')
    fake.start()
    unittest.addModuleCleanup(fake.stop)


class UnitsTests(unittest.TestCase):
    def test_price_level_cannot_choose_the_dollar_unit(self):
        # Modern penny stocks and old >$1,000 stocks both defeat the median heuristic.
        rows = [{'type': 'SH', 'shares': 100, 'value': 50}]
        self.assertEqual(f.unit_scale(rows, '2023-01-03')[0], 1)
        rows[0]['value'] = 200
        self.assertEqual(f.unit_scale(rows, '2022-12-30')[0], 1000)
        self.assertEqual(f.unit_scale([], '2022-12-30')[0], 1000)

    def test_unknown_date_refuses_to_publish_a_guessed_amount(self):
        with patch.object(f, 'filing_docs', return_value=(table([('X','123456789',50,100)]), cover())):
            doc, why = f.one_doc('unknown-date', 'fixture')
        self.assertIsNone(doc)
        self.assertIn('제출일', why)

    def test_late_amendment_to_an_old_quarter_uses_its_own_filing_date(self):
        docs = {'base': (table([('X','123456789',200,100)]),cover(total=200,lines=1)),
                'amend': (table([('Y','222222222',50,100)]),cover(amend='NEW HOLDINGS',no=1,total=50,lines=1))}
        q = {'period':'2022-09-30','filed':'2022-11-14','accession':'base','amended_by':['amend']}
        with patch.object(f,'filing_docs',side_effect=lambda acc,_:docs[acc]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(f.apply_amendments([q],'fixture',{'amend':'2025-01-08'}),(1,[]))
        self.assertEqual(q['total'],200050)


class SkippedFilingsTests(unittest.TestCase):
    def test_old_text_and_amendment_are_discovered_once_without_fake_quarters(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'book.json'
            inv=SimpleNamespace(output=out,since=2013,name={'ko':'샘플'})
            recent={'period':'2026-03-31','filed':'2026-05-14','accession':'recent'}
            old={'period':'2013-03-31','filed':'2013-05-14','accession':'text'}
            amendment={**old,'accession':'text-amend'}
            ignored={**old,'period':'2012-12-31','accession':'outside'}
            out.write_text(json.dumps({'quarters':[{**recent,'holdings':[],'total':0}]}),encoding='utf-8')
            with patch.dict(os.environ,{'SEC_CONTACT':'fixture'}), patch.object(f,'configure',return_value=inv), \
                 patch.object(f,'OUT',str(out)), patch.object(f,'ALERT',str(Path(tmp)/'alert.txt')), \
                 patch.object(f,'list_filings',return_value=([ignored,old,recent],[amendment])), \
                 patch.object(f,'filing_docs',return_value=(f.NO_XML,None)) as fetch, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(f.main('sample'),0)
                self.assertEqual(fetch.call_count,2)
                first=out.read_bytes()
                fetch.reset_mock()
                self.assertEqual(f.main('sample'),0)
                fetch.assert_not_called()
                self.assertEqual(first,out.read_bytes())
            book=json.loads(first)
            self.assertEqual(len(book['quarters']),1)
            self.assertEqual(len(book['skipped_filings']),2)
            self.assertEqual(watch.changed(inv,[recent,old,amendment,ignored]),[])
            # A genuinely new amendment is still detected.
            new={**amendment,'accession':'later'}
            self.assertEqual(watch.changed(inv,[new]),[new])

    def test_xml_amendment_of_a_text_original_is_a_known_state_not_a_weekly_failure(self):
        # 오크트리 2013-03-31: 원본은 텍스트, 정정(0000949509-13-000021)만 XML.
        # 합칠 원본이 없으니 기록만 하고 초록불. 통신 실패만 실패로 셉니다.
        for amend_doc,code in [('<xml/>',0),(None,1)]:
            with self.subTest(amend_doc=amend_doc),tempfile.TemporaryDirectory() as tmp:
                out=Path(tmp)/'book.json'
                inv=SimpleNamespace(output=out,since=2013,name={'ko':'샘플'})
                recent={'period':'2026-03-31','filed':'2026-05-14','accession':'recent'}
                old={'period':'2013-03-31','filed':'2013-05-14','accession':'text'}
                amendment={**old,'filed':'2013-11-14','accession':'xml-amend'}
                out.write_text(json.dumps({'quarters':[{**recent,'holdings':[],'total':0}]}),encoding='utf-8')
                docs={'text':(f.NO_XML,None),'xml-amend':(amend_doc,None)}
                with patch.dict(os.environ,{'SEC_CONTACT':'fixture'}), patch.object(f,'configure',return_value=inv), \
                     patch.object(f,'OUT',str(out)), patch.object(f,'ALERT',str(Path(tmp)/'alert.txt')), \
                     patch.object(f,'list_filings',return_value=([old,recent],[amendment])), \
                     patch.object(f,'filing_docs',side_effect=lambda acc,_:docs[acc]) as fetch, \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(f.main('sample'),code)
                    if code:
                        continue
                    fetch.reset_mock()
                    self.assertEqual(f.main('sample'),0)
                    fetch.assert_not_called()
                reasons={s['accession']:s['reason'] for s in json.loads(out.read_text())['skipped_filings']}
                self.assertEqual(reasons,{'text':'pre-xml','xml-amend':'original-pre-xml'})

    def test_failed_text_request_is_not_recorded_as_intentionally_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'book.json'
            prev={'quarters':[{'period':'2026-03-31','accession':'known','holdings':[]}]}
            out.write_text(json.dumps(prev),encoding='utf-8')
            before=out.read_bytes()
            row={'period':'2013-03-31','filed':'2013-05-14','accession':'unknown'}
            with patch.dict(os.environ,{'SEC_CONTACT':'fixture'}),patch.object(f,'OUT',str(out)), \
                 patch.object(f,'list_filings',return_value=([row],[])), \
                 patch.object(f,'filing_docs',return_value=(None,None)),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(f.main(),1)
            self.assertEqual(before,out.read_bytes())


class BookSafetyTests(unittest.TestCase):
    def test_one_missing_active_book_preserves_both_investors_price_cache(self):
        for missing in [True,False]:
            with self.subTest(missing=missing),tempfile.TemporaryDirectory() as tmp:
                a,b,out=(Path(tmp)/name for name in ['a.json','b.json','prices.json'])
                a.write_text(json.dumps({'quarters':[{'period':'2026-03-31','holdings':[
                    {'cusip':'123456789','shares':10,'value':100,'name':'A'}]}]}),encoding='utf-8')
                if not missing:
                    b.write_text('{"quarters":[]}',encoding='utf-8')
                out.write_text('{"series":{"123456789":{},"987654321":{}}}',encoding='utf-8')
                before=out.read_bytes()
                # 이미 공개한 투자자라 투자자 주가 파일이 있다 — 책만 사라진 경우.
                per=Path(tmp)/'per'; per.mkdir(); (per/'b.json').write_text('{}',encoding='utf-8')
                invs=[SimpleNamespace(slug='a',output=a),SimpleNamespace(slug='b',output=b)]
                with patch.object(registry,'load',return_value=invs),patch.object(prices,'OUT',out), \
                     patch.object(prices,'PER',per), \
                     patch.object(sys,'argv',['fetch_prices.py']),patch.object(prices,'request') as request:
                    with self.assertRaises(ValueError):
                        prices.main()
                    request.assert_not_called()
                self.assertEqual(out.read_bytes(),before)

    def test_a_skipped_investor_never_prunes_the_shared_price_cache(self):
        # 책도 투자자 파일도 없는 투자자는 새 투자자로 보고 건너뛴다. 그래도 창고에서
        # 다른 종목을 지우지 않는다 — 둘 다 잃은 것일 수도 있기 때문이다.
        with tempfile.TemporaryDirectory() as tmp:
            a,b,out=(Path(tmp)/name for name in ['a.json','b.json','prices.json'])
            a.write_text(json.dumps({'quarters':[{'period':'2026-03-31','holdings':[
                {'cusip':'123456789','shares':10,'value':100,'name':'A'}]}]}),encoding='utf-8')
            keep={'ticker':'B','values':[['2026-09-18',1]]}
            out.write_text(json.dumps({'series':{'123456789':{'ticker':'A','values':[['2026-09-18',1]]},
                                                 '987654321':keep}}),encoding='utf-8')
            per=Path(tmp)/'per'; per.mkdir()
            invs=[SimpleNamespace(slug='a',output=a,cik=''),SimpleNamespace(slug='b',output=b,cik='')]
            done={'method':'split-adjusted-close','series':{'123456789':{'ticker':'A','values':[['2026-09-19',2]]}}}
            with patch.object(registry,'load',return_value=invs),patch.object(prices,'OUT',out), \
                 patch.object(prices,'PER',per),patch.object(sys,'argv',['fetch_prices.py']), \
                 patch.object(prices,'collect',return_value=(done,[])), \
                 patch.object(prices,'ROOT',ROOT),contextlib.redirect_stdout(io.StringIO()):
                prices.main()
            saved=json.loads(out.read_text())['series']
            self.assertEqual(saved['987654321'],keep)
            self.assertEqual(saved['123456789']['values'],[['2026-09-19',2]])
            self.assertTrue((per/'a.json').exists())
            self.assertFalse((per/'b.json').exists())

    def test_options_and_principal_are_not_requested_as_stock_prices_or_labels(self):
        share={'cusip':'H1467J104','name':'Chubb','value':100,'shares':10}
        option={**share,'cusip':'G01767105','putCall':'CALL'}
        principal={**share,'cusip':'123456789','type':'PRN'}
        book={'quarters':[{'period':'2026-03-31','holdings':[share,option,principal]}]}
        self.assertEqual(set(prices.required_cusips([book])),{'H1467J104'})
        self.assertEqual(set(prices.first_seen([book])),{'H1467J104'})
        self.assertEqual(tickers.wanted_tickers([book])[0],{'H1467J104'})
        self.assertEqual(set(sectors.issuer_names([book])),{'H1467J'})


class AuxiliaryRetryTests(unittest.TestCase):
    def test_sec_company_dictionary_and_figi_array_are_parsed_independently(self):
        payload={'0':{'cik_str':896159,'ticker':'CB','title':'Chubb Limited'}}
        response=io.BytesIO(json.dumps(payload).encode())
        response.headers={}
        with patch.object(tickers.urllib.request,'urlopen',return_value=response), contextlib.redirect_stdout(io.StringIO()):
            index=tickers.sec_index('fixture')
        self.assertEqual(tickers.sec_lookup(index,'Chubb Limited')[0],'CB')
        response=io.BytesIO(json.dumps([{'data':[{'ticker':'CB','exchCode':'US'}]}]).encode())
        response.status=200
        with patch.object(tickers.urllib.request,'urlopen',return_value=response):
            self.assertEqual(tickers.ask(['H1467J104'])[0],{'H1467J104':'CB'})

    def test_incomplete_or_failed_figi_responses_are_not_cached_as_not_found(self):
        for payload in [[], {'error':'timeout'}, [{'error':'server failed'}]]:
            with self.subTest(payload=payload):
                response=io.BytesIO(json.dumps(payload).encode())
                response.status=200
                with patch.object(tickers.urllib.request,'urlopen',return_value=response),self.assertRaises(ValueError):
                    tickers.ask(['H1467J104'])

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name)/'labels.json'
        self.books=[{'quarters':[{'period':'2026-03-31','holdings':[
            {'cusip':'H1467J104','name':'CHUBB'}, {'cusip':'G01767105','name':'AON'}]}]}]

    def run_tickers(self, ask, lookup=None, contact='fixture'):
        with patch.dict(os.environ,{'SEC_CONTACT':contact}),patch.object(tickers,'OUT',self.out), \
             patch.object(tickers,'books',return_value=self.books),patch.object(tickers,'ask',side_effect=ask) as calls, \
             patch.object(tickers,'BATCH',1),patch.object(tickers.time,'sleep'), \
             patch.object(tickers,'sec_index',return_value={}), \
             patch.object(tickers,'sec_lookup',side_effect=lookup or (lambda *_:('','',''))), \
             contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            result=tickers.main()
        return result,calls

    def test_partial_ticker_failure_is_red_and_retried_on_the_next_run(self):
        def flaky(cs,_):
            if cs==['G01767105']: raise TimeoutError('fixture')
            return {'H1467J104':'CB'},'fixture'
        self.assertEqual(self.run_tickers(flaky)[0],1)
        data=json.loads(self.out.read_text())
        self.assertEqual(data['H1467J104'],'CB')
        self.assertNotIn('G01767105',data)
        self.assertEqual(data['_retry'],['G01767105'])
        result,calls=self.run_tickers(lambda cs,_:({cs[0]:'AON'},'fixture'))
        self.assertEqual(result,0)
        self.assertEqual(calls.call_args[0][0],['G01767105'])
        self.assertNotIn('_retry',json.loads(self.out.read_text()))

    def test_successful_fallback_recovers_failed_ticker_request(self):
        self.assertEqual(self.run_tickers(lambda *_: (_ for _ in ()).throw(TimeoutError()),
                                         lookup=lambda _idx,name:(name,'','1'))[0],0)
        self.assertNotIn('_retry',json.loads(self.out.read_text()))

    def test_confirmed_unknown_tickers_are_cached_not_retried_immediately(self):
        self.assertEqual(self.run_tickers(lambda *_:({},'not found'))[0],0)
        result,calls=self.run_tickers(lambda *_:self.fail('cached unknown requested'))
        self.assertEqual(result,0)
        calls.assert_not_called()

    def run_sectors(self, sic, lookup=None):
        with patch.dict(os.environ,{'SEC_CONTACT':'fixture'}),patch.object(sectors,'OUT',self.out), \
             patch.object(sectors,'books',return_value=self.books),patch.object(sectors,'sic_of',side_effect=sic) as calls, \
             patch.object(sectors.time,'sleep'),patch.object(sectors,'sec_index',return_value={}), \
             patch.object(sectors,'sec_lookup',side_effect=lookup or (lambda _idx,name:('',name,name))), \
             contextlib.redirect_stdout(io.StringIO()):
            result=sectors.main()
        return result,calls

    def test_partial_sector_failure_is_saved_and_retried_without_a_new_filing(self):
        # sic_of returns numeric CIKs in production; map the names explicitly.
        lookup=lambda _,name:('',name,'1' if name=='CHUBB' else '2')
        def first(cik,_):
            if cik=='2': raise TimeoutError('fixture')
            return ('6331','Insurance'),'fixture'
        self.assertEqual(self.run_sectors(first,lookup)[0],1)
        data=json.loads(self.out.read_text())
        self.assertEqual(data['H1467J']['sic'],'6331')
        self.assertNotIn('G01767',data)
        self.assertEqual(data['_retry'],['G01767'])
        result,calls=self.run_sectors(lambda *_:(('6411','Agents'),'fixture'),lookup)
        self.assertEqual(result,0)
        self.assertEqual(calls.call_count,1)
        self.assertNotIn('_retry',json.loads(self.out.read_text()))

    def test_all_names_unknown_is_not_a_network_failure(self):
        result,calls=self.run_sectors(lambda *_:self.fail('no CIK'),lambda *_:('','',''))
        self.assertEqual(result,0)
        calls.assert_not_called()
        self.assertNotIn('_retry',json.loads(self.out.read_text()))
        result,calls=self.run_sectors(lambda *_:self.fail('cached unknown requested'))
        self.assertEqual(result,0)
        calls.assert_not_called()


if __name__=='__main__':
    unittest.main()


ROOT = Path(__file__).resolve().parents[2]


class FilerUnitTests(unittest.TestCase):
    """2023년 이후에도 천 달러로 내는 곳이 있습니다(드러켄밀러·클라만, 정찰 2·3차).
    날짜 규칙만 보면 금액이 1000배 작아집니다. 직전 분기 가격으로 가립니다."""

    @staticmethod
    def raw(q, scale):
        # 저장된 분기(달러)를 공시가 적었을 모양으로 되돌립니다.
        return [{'cusip': h['cusip'], 'value': h['value'] / scale, 'shares': h['shares'],
                 'type': h.get('type') or 'SH', 'putCall': h.get('putCall', '')}
                for h in q['holdings']]

    def book(self):
        b = json.loads((ROOT / 'data/titans/berkshire.json').read_text(encoding='utf8'))
        return [q for q in b['quarters'] if q.get('unit')]

    def test_28_years_of_berkshire_read_exactly_as_before(self):
        # 이 장치가 멀쩡한 분기를 한 번이라도 뒤집으면 안 됩니다.
        qs = self.book()
        for prev, q in zip(qs, qs[1:]):
            scale = f.UNIT_OF[q['unit']]
            habit = f.UNIT_OF[prev['unit']] if f.date_scale(prev['filed']) == f.date_scale(q['filed']) else None
            got = f.unit_by(self.raw(q, scale), q['filed'], f.anchor_prices(prev['holdings']), habit)
            self.assertEqual(got, (scale, 'date'), q['period'])

    def test_a_filer_still_writing_thousands_after_2023_is_caught(self):
        qs = [q for q in self.book() if q['unit'] == 'usd']
        for prev, q in zip(qs, qs[1:]):
            got = f.unit_by(self.raw(q, 1000), q['filed'], f.anchor_prices(prev['holdings']), None)
            self.assertEqual(got, (1000, 'prev-quarter'), q['period'])

    def test_few_shared_names_follow_the_previous_quarter_of_the_same_era(self):
        rows = [{'cusip': 'NEW000100', 'value': 50, 'shares': 1000, 'type': 'SH', 'putCall': ''}]
        self.assertEqual(f.unit_by(rows, '2025-05-15', {'OLD000100': 10.0}, 1000), (1000, 'habit'))
        self.assertEqual(f.unit_by(rows, '2025-05-15', None, None), (1, 'date'))

    def test_the_collector_stores_dollars_for_a_thousands_filer(self):
        def tab(v):
            return table([('A', '111111111', v, 100), ('B', '222222222', v, 100), ('C', '333333333', v, 100)])
        docs = {'q1': (tab(5), cover(total=15, lines=3)),        # 2022 · 천 달러 · $50/주
                'q2': (tab(6), cover(total=18, lines=3))}        # 2024 · 그래도 천 달러 · $60/주
        filings = [{'period': '2022-09-30', 'filed': '2022-11-14', 'accession': 'q1'},
                   {'period': '2024-09-30', 'filed': '2024-11-14', 'accession': 'q2'}]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'book.json'
            with patch.dict(os.environ, {'SEC_CONTACT': 'fixture'}), patch.object(f, 'OUT', str(out)), \
                    patch.object(f, 'ALERT', str(Path(tmp) / 'alert.txt')), \
                    patch.object(f, 'list_filings', return_value=(filings, [])), \
                    patch.object(f, 'filing_docs', side_effect=lambda acc, _: docs[acc]), \
                    contextlib.redirect_stdout(io.StringIO()):
                f.main()
            q2 = json.loads(out.read_text())['quarters'][-1]
        self.assertEqual(q2['total'], 18000)
        self.assertEqual((q2['unit'], q2['unit_by']), ('thousands', 'prev-quarter'))
