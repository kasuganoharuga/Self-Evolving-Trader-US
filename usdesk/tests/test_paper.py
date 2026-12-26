import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from usdesk import market as m, paper as p


def day(iso):
    return m.DAYS[m.datetime.fromisoformat(iso).date()]


def bar(start, price=100, high=102, low=98):
    return dict(time=start, end=start+1800, open=price,high=high,low=low,close=price,volume=100)


class CashTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = day("2026-12-24")
        self.b = p.blank()

    def buy(self,**kw):
        return p.place(self.b,p.Ticket(symbol="AAPL",side="buy",qty=10,**kw),100,self.start)

    def test_does_not_use_past_bar(self):
        self.buy()
        p.match(self.b,"AAPL",[bar(self.start-1800)])
        self.assertEqual(self.b["positions"],{})
        p.match(self.b,"AAPL",[bar(self.start)])
        self.assertEqual(self.b["cash"],p.START-100000)

    def test_gap_down_at_open(self):
        self.buy(stop=95,target=105)
        p.match(self.b,"AAPL",[bar(self.start),bar(self.start+1800,90,98,88)])
        self.assertEqual(self.b["realized"],-10000)
        self.assertEqual(self.b["positions"],{})

    def test_known_gap_up_first(self):
        self.buy(stop=95,target=105)
        p.match(self.b,"AAPL",[bar(self.start),bar(self.start+1800,112,120,90)])
        self.assertEqual(self.b["realized"],12000)

    def test_ambiguous_both(self):
        self.buy(stop=95,target=105)
        p.match(self.b,"AAPL",[bar(self.start,100,108,94)])
        self.assertEqual(self.b["realized"],-5000)

    def test_limit_no_early_target(self):
        self.buy(limit=96,stop=92,target=105)
        p.match(self.b,"AAPL",[bar(self.start,100,110,94)])
        self.assertEqual(self.b["orders"][0]["side"],"protect")
        self.assertEqual(self.b["positions"]["AAPL"]["cost"],96000)

    def test_explicit_cancel_and_reserve(self):
        o=self.buy(limit=96)
        self.assertEqual(o["reserved"],96000)
        p.match(self.b,"AAPL",[bar(self.start)])
        p.cancel(self.b,o["id"])
        self.assertFalse(self.b["orders"])
        self.assertFalse(self.b["trades"])

    def test_sell_no_margin(self):
        req=p.Ticket(symbol="AAPL",side="sell",qty=1)
        with self.assertRaises(m.Problem):
            p.place(self.b,req,100,self.start)
        with self.assertRaises(m.Problem):
            self.buy(limit=12000)

    def test_gap_past_budget_reject(self):
        p.place(self.b,p.Ticket(symbol="AAPL",side="buy",qty=1000),100,self.start)
        p.match(self.b,"AAPL",[bar(self.start,101)])
        self.assertEqual(self.b["trades"][0]["side"],"reject")
        self.assertEqual(self.b["cash"],p.START)

    def test_replay_ledger_restart_and_sell(self):
        self.buy()
        p.match(self.b,"AAPL",[bar(self.start)])
        with tempfile.TemporaryDirectory() as t, patch.object(p,"FILE",Path(t)/"test.ledger"):
            p.commit(self.b)
            b=p.book()
            req=p.Ticket(symbol="AAPL",side="sell",qty=3,limit=103)
            p.place(b,req,100,self.start+1800)
            p.match(b,"AAPL",[bar(self.start+1800,104,105,101)])
            p.commit(b)
            self.assertEqual(p.book()["positions"]["AAPL"],dict(qty=7,cost=70000))
            self.assertEqual(p.book()["realized"],1200)

    def test_duplicate_and_incorrect_prices(self):
        for kw in [dict(stop=103),dict(limit=100.123),dict(target=99),dict(limit=0.001)]:
            with self.assertRaises(m.Problem):
                self.buy(**kw)
        self.buy()
        with self.assertRaises(m.Problem):
            self.buy()

    def test_missing_bar_blocks(self):
        o=self.buy()
        p.match(self.b,"AAPL",[bar(self.start+1800)])
        self.assertIn("issue",o)
        self.assertEqual(self.b["positions"],{})

    def test_stale_no_submit(self):
        with patch.object(m,"bars",return_value=[bar(self.start)]):
            with self.assertRaises(m.Problem):
                p.submit({},p.Ticket(symbol="AAPL",side="buy",qty=1),self.end+3600)


class CalendarTests(unittest.TestCase):
    def test_session_and_weekend(self):
        op,cl=day("2026-12-24")
        self.assertEqual(cl-op,3.5*3600)
        self.assertEqual(m.next_slot(cl),day("2026-12-28")[0])
        self.assertTrue(m.clock(cl-1)["open"])
        self.assertFalse(m.clock(cl)["open"])
        self.assertEqual(m.last_due(cl+m.BUFFER),cl-1800)
        self.assertEqual(m.last_due(cl+m.BUFFER-1),cl-3600)

    def test_dst(self):
        op,_=day("2026-03-06")
        new,_=day("2026-03-09")
        self.assertEqual(new-op,71*3600)
        self.assertEqual(m.et(new).hour,9)

    def test_complete_groups(self):
        op,cl=day("2026-12-24")
        rows=[dict(bar(t),adjusted=False) for t in range(op,cl,1800)]
        with patch.object(m,"bars",return_value=rows):
            self.assertEqual(len(m.series({},"1h")),4)
            self.assertEqual(m.series({},"4h")[0]["end"],cl)
        with patch.object(m,"bars",return_value=rows[:-1]):
            self.assertEqual(m.series({},"4h"),[])

    def test_stock_symbols(self):
        self.assertEqual(m.symbol("brk b"),"BRK.B")
        for x in ("../AAPL","NASDAQ:AAPL","BTCUSDT","TSLA1","/file"):
            with self.assertRaises(m.Problem):
                m.symbol(x)

    def test_no_leak_from_later_candles(self):
        from usdesk.tests.fixtures import sample
        d=sample()
        a=m.analyze(d,"1d",10)
        d["bars"]["1d"]["high"][-1]*=2
        self.assertEqual(a,m.analyze(d,"1d",10))
        with patch.object(p,"commit",side_effect=AssertionError):
            r=p.replay(d,"1d",10,2,1.5,2)
        self.assertGreater(r["trades"][0]["time"],a["asof"])

    def test_delayed_in_progress_bar(self):
        op,_=day("2026-12-24")
        rows=[bar(op),bar(op+1800)]
        doc={"received":op+1800+m.BUFFER,"bars":{"30m":{k:[r[k] for r in rows] for k in rows[0]}}}
        self.assertEqual(len(m.bars(doc,"30m")),1)
        doc["bars"]["30m"]["high"][0]=95
        with self.assertRaises(m.Problem):
            m.bars(doc,"30m")
