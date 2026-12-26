"""Offline tests only. No real broker, credentials, model requests or user ledger."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from usdesk import robot as r, autopilot as loop, ibkr, market as m, selection, research, server

def stamp(h,mn,day=28):
    return int(datetime(2026,12,day,h,mn,tzinfo=m.NY).timestamp())


NOW=stamp(10,22)
BAR=stamp(9,30)
START=stamp(10,30)
A=dict(symbol="XYZ",conid=9000,price=100.,atr=1.,asof=BAR+1800,signal=[["上行",60],["震荡",50]])
REPORT=selection.Report(summary="test",picks=[selection.View(id=1,action="BUY",reason="test")])
DOC={"symbol":"XYZ","conid":9000}
def candle(t=START,op=100.,high=100.1,low=99.9):
    return {"time":t,"end":t+1800,"open":op,"low":low,"high":high,"close":op}


def settle(d,rows):
    with patch.object(m,"bars",return_value=rows):
        r.settle(d,{"XYZ":DOC},rows[-1]["end"]+m.BUFFER+1)


class Limits(unittest.TestCase):
    def test_settings(self):
        for invalid in [dict(cap=-1),dict(cap=True),dict(live=True),dict(model="custom"),
                        dict(interval=2),dict(stopATR=float("nan")),dict(maxPositions=0),
                        dict(universe="options"),dict(singlePct=101)]:
            with self.assertRaises(ValidationError):
                r.Settings(**invalid)

    def test_cap_reserved_and_filled(self):
        d=r.new()
        for j in range(10):
            r.signal(d,{**A,"symbol":"A"+chr(65+j),"conid":100+j},"BUY",NOW)
        self.assertEqual(len(d["book"]["orders"]),4)
        f=r.funds(d)
        self.assertEqual(f["reserved"],480000)
        self.assertLessEqual(f["used"],500000)
        self.assertEqual(f["available"],20000)
        with self.assertRaises(m.Problem):
            r.configure(d,r.Settings(cap=3000))

    def test_cash_profit_cannot_escape_cap(self):
        d=r.new(r.Settings(cap=1000,singlePct=100,riskPct=5))
        b=d["book"]
        b["realized"]=999999
        b["cash"]+=b["realized"]
        r.signal(d,A,"BUY",NOW)
        self.assertEqual(r.funds(d)["available"],0)
        self.assertEqual(r.funds(d)["used"],100000)
        settle(d,[candle()])
        self.assertEqual(r.funds(d)["cost"],100000)
        self.assertEqual(r.funds(d)["reserved"],0)
        r.check(d)

    def test_risk_and_rejections(self):
        d=r.new()
        r.signal(d,{**A,"atr":5.0},"BUY",NOW)
        self.assertEqual(d["book"]["orders"][0]["qty"],3)
        r.signal(d,A,"BUY",NOW)
        self.assertEqual(d["book"]["seq"],1)
        for item,side in [(dict(price=99999),"BUY"),(dict(price=1),"BUY"),
                          (dict(asof=BAR),"BUY"),({},"EXIT"),({},"WATCH")]:
            x=r.new()
            r.signal(x,{**A,**item},side,NOW)
            self.assertFalse(x["book"]["orders"])

    def test_future_only_and_protected(self):
        d=r.new()
        r.signal(d,A,"BUY",NOW)
        self.assertEqual(d["book"]["orders"][0]["after"],START)
        settle(d,[candle(BAR)])
        self.assertEqual(d["book"]["positions"],{})
        settle(d,[candle()])
        self.assertEqual(d["book"]["orders"][0]["side"],"protect")
        r.pause(d,NOW)
        self.assertEqual(len(d["book"]["orders"]),1)
        settle(d,[candle(START+1800,op=100,high=110,low=96)])
        self.assertFalse(d["book"]["positions"])
        self.assertEqual(d["book"]["trades"][-1]["reason"],"止损")
        self.assertEqual(r.funds(d)["pnl"],-1800)
        self.assertEqual(d["dd"],1800)

    def test_missing_bar_and_expiry(self):
        d=r.new()
        r.signal(d,A,"BUY",NOW)
        settle(d,[candle(START+1800)])
        self.assertIn("issue",d["book"]["orders"][0])
        settle(d,[candle(x,106,108,105) for x in [START,START+1800]])
        self.assertEqual(r.funds(d)["used"],0)
        self.assertFalse(d["book"]["orders"])

    def test_manual_closed_and_exit(self):
        d=r.new()
        now=stamp(21,0,25)
        r.signal(d,{**A,"asof":m.last_due(now)+1800},"BUY",now)
        op=stamp(9,30)
        self.assertEqual(d["book"]["orders"][0]["after"],op)
        settle(d,[candle(op)])
        r.signal(d,A,"EXIT",NOW)
        settle(d,[candle(op+1800),candle(op+3600,101,102,101)])
        self.assertFalse(d["book"]["positions"])
        self.assertEqual(d["book"]["trades"][-1]["reason"],"AI 退出")

    def test_calendar(self):
        d=r.new()
        self.assertEqual(r.window(d,stamp(22,0,25)),(stamp(10,20),False))
        self.assertTrue(r.window(d,NOW)[1])
        self.assertFalse(r.window(d,stamp(10,31))[1])
        self.assertFalse(r.window(d,stamp(15,51))[1])
        self.assertFalse(r.window(d,stamp(12,55,24))[1])
        d.update(day=r.today(NOW),count=6)
        self.assertEqual(r.window(d,NOW)[0],stamp(10,20,29))


class Controller(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.e=loop.Engine(Path(td.name)/"book.json")
        self.enterContext(patch.object(server.live_limits,"DB",Path(td.name)/"limits.db"))
        self.enterContext(patch.object(loop.time,"time",return_value=NOW))
        self.enterContext(patch.object(ibkr.login,"connected",return_value=True))
        self.enterContext(patch.object(research,"key",return_value="dummy"))
        self.enterContext(patch.object(selection,"collect",return_value=({"XYZ":DOC},["test"],[])))
        self.enterContext(patch.object(selection,"features",return_value=A))
        self.evaluate=self.enterContext(patch.object(selection,"evaluate",return_value=(REPORT,[99,111])))

    def test_one_call_durable(self):
        self.e.control("once")
        self.e.poll(list)
        d=self.e.state()
        self.assertFalse(d["enabled"])
        self.assertEqual(len(d["history"]),1)
        self.assertEqual(d["tokens"],[99,111])
        self.assertEqual(d["count"],1)
        self.assertEqual(d["orders"][0]["qty"],12)
        fresh=loop.Engine(self.e.path)
        with self.assertRaises(m.Problem):
            fresh.control("once")
        fresh.control("enable")
        fresh.poll(list)
        self.evaluate.assert_called_once()
        fresh.control("pause")
        self.assertFalse(fresh.state()["orders"])

    def test_enable_and_pause_in_flight(self):
        def pause(*args):
            self.e.control("pause")
            return REPORT,[10,12]
        self.evaluate.side_effect=pause
        self.e.control("enable")
        self.e.poll(list)
        self.assertFalse(self.e.state()["enabled"])
        self.assertFalse(self.e.state()["orders"])
        self.assertEqual(self.e.state()["count"],1)

    def test_error_no_retries(self):
        self.evaluate.side_effect=m.Problem("failed")
        self.e.control("enable")
        self.e.poll(list)
        self.assertEqual(self.e.state()["issue"],"failed")
        fresh=loop.Engine(self.e.path)
        fresh.poll(list)
        self.evaluate.assert_called_once()
        self.assertFalse(fresh.state()["orders"])

    def test_quota_and_clock(self):
        self.e.settings(r.Settings(calls=1))
        self.e.control("enable")
        with patch.object(loop.time,"time",return_value=stamp(21,0,25)):
            self.e.poll(list)
            self.evaluate.assert_not_called()
        self.evaluate.return_value=(selection.Report(summary="test",picks=[]),[15,10])
        self.e.poll(list)
        with patch.object(loop.time,"time",return_value=stamp(11,22)):
            self.e.poll(list)
        self.evaluate.assert_called_once()

    def test_api_cannot_escalate(self):
        with patch.object(server,"engine",self.e):
            c=TestClient(server.app,base_url=ibkr.ORIGIN)
            h={"Origin":ibkr.ORIGIN,"x-desk-key":server.TOKEN}
            cfg=r.Settings().model_dump()
            self.assertEqual(c.post("/api/ai-sim/enable",json={"confirm":True}).status_code,403)
            for op,body in [("live",{"confirm":True}),("enable",{"confirm":False}),("once",{"confirm":True,"order":True}),
                            ("settings",dict(cfg,live=True)),("settings",dict(cfg,model="fake")),("settings",{"cap":10})]:
                self.assertEqual(c.post("/api/ai-sim/"+op,json=body,headers=h).status_code,400)
            self.assertEqual(c.post("/api/ai-sim/settings",json=dict(cfg,cap=1111),headers=h).status_code,200)
            self.assertEqual(self.e.state()["available"],111100)
            self.assertFalse(self.e.state()["enabled"])
            self.evaluate.assert_not_called()


class Claude(unittest.TestCase):
    def test_prompt_and_strict_response(self):
        with patch.object(research,"key",return_value="dummy"),patch.object(selection.httpx,"Client") as http:
            client=http.return_value.__enter__.return_value
            resp=client.post.return_value
            resp.status_code=200
            def ask(picks):
                resp.json.return_value=dict(stop_reason="end_turn",content=[dict(type="text",text=json.dumps(
                   {"summary":"test","picks":picks}))])
                return selection.evaluate([A],"claude-sonnet-5-6",False)
            view=dict(id=1,action="BUY",reason="test")
            self.assertEqual(ask([view])[0],REPORT)
            payload=client.post.call_args.kwargs["json"]
            self.assertNotIn("tools",payload)
            self.assertNotIn("XYZ",str(payload))
            self.assertNotIn("conid",str(payload))
            for picks in [[view,view],[dict(view,qty=100)],[dict(view,action="TRADE")],[dict(view,id=9)]]:
                with self.assertRaises(m.Problem):
                    ask(picks)
