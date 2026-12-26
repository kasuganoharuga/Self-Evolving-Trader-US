import asyncio
from datetime import datetime, timezone
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock,Mock
from fastapi.testclient import TestClient
from usdesk import ibkr as ib, market, paper, research, server


class ReadOnly(unittest.TestCase):
    def test_unapproved_ports_blocked(self):
        for port in (7495,4001,5000):
            with self.assertRaises(market.Problem):
                with ib.connect(port):
                    self.fail()

    def test_wrong_account_disconnect(self):
        b=Mock()
        b.managedAccounts.return_value=["U123456"]
        b.connectAsync=AsyncMock()
        with patch.object(ib,"IB",return_value=b):
            with self.assertRaises(market.Problem):
                with ib.connect(7497):
                    self.fail()
            b.disconnect.assert_called_once()
            b.reqMarketDataType.assert_not_called()
            b.placeOrder.assert_not_called()

    def test_live_market_data_only(self):
        b=Mock()
        b.managedAccounts.return_value=["U123456"]
        b.connectAsync=AsyncMock()
        with patch.object(ib,"IB",return_value=b):
            with ib.connect(7496) as api:
                self.assertEqual(api.source, "TWS Live 只读")
                b.connectAsync.assert_awaited_once_with("127.0.0.1",7496,clientId=8778,
                                   timeout=5,readonly=True,fetchFields=ib.StartupFetch(0))
                b.reqMarketDataType.assert_called_once_with(3)
            b.disconnect.assert_called_once()
            b.placeOrder.assert_not_called()
            b.whatIfOrderAsync.assert_not_called()
            b.accountSummaryAsync.assert_not_called()
            b.reqPositionsAsync.assert_not_called()
            b.reqAllOpenOrdersAsync.assert_not_called()
            for accounts in (["DU123456"],["U000"],["U1122","U3333"],[]):
                b.managedAccounts.return_value=accounts
                with self.assertRaises(market.Problem):
                    with ib.connect(7496):
                        self.fail()

    def test_mock_local_paper(self):
        b=Mock()
        b.managedAccounts.return_value=["DU999999"]
        b.connectAsync=AsyncMock()
        c=SimpleNamespace(conId=111,symbol="ABC",primaryExchange="NYSE",currency="USD",secType="STK")
        b.reqContractDetailsAsync=AsyncMock(return_value=[SimpleNamespace(contract=c,longName="test co")])
        b.reqHistoricalDataAsync=AsyncMock(return_value=[])
        with patch.object(ib,"IB",return_value=b):
            with ib.connect(7497) as api:
                self.assertTrue(b.connectAsync.call_args.kwargs["readonly"])
                self.assertEqual(b.connectAsync.call_args.kwargs["fetchFields"],ib.StartupFetch(0))
                hit=api.contract("ABC")
                self.assertEqual(hit["conid"],111)
                with self.assertRaises(market.Problem):
                    api.download(hit)
                self.assertTrue(b.reqHistoricalDataAsync.call_args.kwargs["useRTH"])
                self.assertEqual(b.reqHistoricalDataAsync.call_args.kwargs["whatToShow"],"TRADES")
            b.disconnect.assert_called_once()
            b.placeOrder.assert_not_called()

    def test_reject_demo_before_market_data(self):
        b=Mock()
        b.managedAccounts.return_value=["DU000"]
        b.connectAsync=AsyncMock()
        with patch.object(ib,"IB",return_value=b):
            with self.assertRaises(market.Problem):
                with ib.connect(7497):
                    self.fail()
            b.disconnect.assert_called_once()
            b.reqMarketDataType.assert_not_called()
            b.reqMktData.assert_not_called()

    def test_convert_market_data(self):
        t=datetime(2026,12,24,14,30,tzinfo=timezone.utc)
        row=SimpleNamespace(date=t,open=100,high=101,low=100,close=101,volume=9900)
        data=ib.normalize([row],"30m")
        row.date=t.date()
        self.assertEqual(data,ib.normalize([row],"1d"))
        self.assertEqual(data["time"],[int(t.timestamp())])

    def test_minute_requires_following_trade_bar_same_session(self):
        t=datetime(2026,12,24,14,30,tzinfo=timezone.utc)
        now=int(t.timestamp())+20*60
        first=SimpleNamespace(date=t,close=101)
        second=SimpleNamespace(date=t.replace(minute=31),close=200)
        self.assertIsNone(ib.minute_price([first],now))
        self.assertIsNone(ib.minute_price([first,second],now+86400))
        self.assertIsNone(ib.minute_price([first,second],now-1200))
        price=ib.minute_price([first,second],now)
        self.assertEqual(price["price"],101)
        self.assertEqual(price["minuteEnd"],int(second.date.timestamp()))
        self.assertIsNone(price["tick"])
        first.close=float("nan")
        self.assertIsNone(ib.minute_price([first,second],now))

    def test_delayed_data_identified(self):
        reader=ib.Reader(None,None)
        reader._message(1,2188,"")
        self.assertTrue(reader.history_delayed)
        t=datetime(2026,12,24,14,30,tzinfo=timezone.utc)
        q=ib.quote(SimpleNamespace(last=105,marketDataType=3,time=t.replace(minute=48),
                                   delayedLastTimestamp=t))
        self.assertEqual(q["kind"],"延迟")
        self.assertEqual(q["tick"],int(t.timestamp()))
        self.assertGreater(q["received"],q["tick"])

    def test_round_robin_minute_reference(self):
        async def run():
            fallback=ib.Intraday()
            stocks={str(i):(SimpleNamespace(conId=i),None) for i in range(12)}
            now=int(datetime(2026,12,24,15,0,tzinfo=timezone.utc).timestamp())
            broker=Mock()
            broker.reqHistoricalDataAsync=AsyncMock(return_value=[])
            fallback.update(broker,stocks,{},now-86400*4)
            self.assertIsNone(fallback.pending)
            for offset in range(12):
                fallback.update(broker,stocks,{},now+offset*20)
                await asyncio.sleep(0)
                fallback.update(broker,stocks,{},now+offset*20+3)
            self.assertEqual(len(fallback.last),12)
            self.assertEqual(broker.reqHistoricalDataAsync.await_count,12)
            kw=broker.reqHistoricalDataAsync.await_args.kwargs
            self.assertEqual(kw["barSizeSetting"],"1 min")
            self.assertTrue(kw["useRTH"])
            broker.placeOrder.assert_not_called()
            await fallback.stop()
        asyncio.run(run())

    def test_import(self):
        from usdesk.tests.fixtures import sample
        d=sample()
        d["unknown"]="not stored"
        self.assertNotIn("unknown",ib.valid_snapshot(d))
        d["venue"]="UNKNOWN"
        with self.assertRaises(market.Problem):
            ib.valid_snapshot(d)

    def test_bad_model_input(self):
        with self.assertRaises(market.Problem):
            research.parse_note({"content":[{"type":"text","text":"BUY TSLA"}]})


class AppTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(server.app,base_url=ib.ORIGIN)
        self.headers={"Origin":ib.ORIGIN,"x-desk-key":server.TOKEN}
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        from usdesk.tests.fixtures import candles
        from usdesk.autopilot import Engine
        path=candles(self.tmp.name,["AAPL"])
        self.enterContext(patch.object(market,"LOCAL",path))
        self.enterContext(patch.object(server,"LOCAL",path))
        self.enterContext(patch.object(server.live_limits,"DB",path/"test-live.db"))
        self.enterContext(patch.object(server.research,"key",return_value=None))
        self.enterContext(patch.object(server,"engine",Engine(path/"sim.json")))
        self.enterContext(patch.object(server,"WATCH",path/"watch"))
        p=patch.object(paper,"FILE",Path(self.tmp.name)/"test.ledger")
        p.start()
        self.addCleanup(p.stop)

    def test_private(self):
        self.assertEqual(self.client.get("/api/state",headers={"Host":"outside.test"}).status_code,403)
        self.assertEqual(self.client.post("/api/ibkr/test/AAPL/7497").status_code,403)
        self.assertEqual(self.client.post("/api/paper/place",headers={"Origin":"https://elsewhere.test","x-desk-key":server.TOKEN}).status_code,403)
        self.assertEqual(self.client.post("/api/ibkr/order",headers=self.headers).status_code,404)
        self.assertEqual(self.client.get("/static/../local/public-client.id").status_code,404)
        self.assertEqual(self.client.get("/docs").status_code,404)

    def test_chart_order_and_cancel(self):
        res=self.client.get("/api/chart/AAPL/1d")
        self.assertEqual(res.status_code,200)
        self.assertNotIn("sk-ant-",res.text)
        self.assertNotIn("sk-ant-",self.client.get("/api/state").text)
        new={"symbol":"AAPL","side":"buy","qty":2,"limit":100.0}
        with patch.object(server.m,"last_due",return_value=0),patch.object(paper,"last_due",return_value=0):
            self.assertEqual(self.client.post("/api/paper/place",headers=self.headers,json=new).status_code,200)
            account=self.client.get("/api/state").json()["account"]
            self.assertEqual(account["available"],paper.START-20000)
            res=self.client.post("/api/paper/cancel/1",headers=self.headers)
            self.assertEqual(res.status_code,200)
            self.assertEqual(paper.book()["orders"],[])
            new["transmit"]=True
            self.assertEqual(self.client.post("/api/paper/place",headers=self.headers,json=new).status_code,400)

    def test_callback(self):
        resp=self.client.get("/oauth/callback?code=invalid&state=bad",follow_redirects=False)
        self.assertEqual(resp.status_code,404)
        self.assertEqual(self.client.post("/api/ibkr/connect",headers=self.headers).status_code,404)
        self.assertEqual(resp.headers["referrer-policy"],"no-referrer")
