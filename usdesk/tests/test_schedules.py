"""All broker calls mocked. No live account, network access or persistent user queue."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal
import io
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import AsyncMock,Mock,patch

from fastapi.testclient import TestClient
from ib_async import OrderState
from ib_async._proto.orders import createPlaceOrderRequestProto
from pydantic import ValidationError
from usdesk import schedules as q, schedule_review as runner, server, ibkr, market
from usdesk.market import Problem


def ts(s):
    return int(datetime.fromisoformat(s+"+00:00").timestamp())


NOW=ts("2026-12-25 20:10")
OPEN=ts("2026-12-28 14:30")
CLOSE=ts("2026-12-28 21:00")
STOCK=dict(symbol="TEST",venue="NASDAQ",conid=987654)
BASE=dict(mode="LIVE",symbol="TEST",qty=3,action="BUY",price="12.34",
          conid=STOCK["conid"],start=OPEN,end=CLOSE)


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.enterContext(patch.object(q,"DB",Path(d.name)/"queue.db"))
        self.enterContext(patch.object(q.live_limits,"DB",Path(d.name)/"limits.db"))
        self.enterContext(patch.object(q.time,"time",return_value=NOW))
        self.ib=Mock()
        self.enterContext(patch.object(runner,"IB",return_value=self.ib))
        self.account="U123456"
        self.ib.isConnected.return_value=True
        self.ib.connectAsync=AsyncMock()
        self.ib.managedAccounts.return_value=[self.account]
        self.ib.reqCurrentTimeAsync=AsyncMock(return_value=datetime.fromtimestamp(NOW,timezone.utc))
        self.ib.reqContractDetailsAsync=AsyncMock(return_value=[NS(contract=NS(conId=STOCK["conid"],
            primaryExchange="NASDAQ",secType="STK",currency="USD",symbol="TEST"))])
        self.ib.reqAllOpenOrdersAsync=AsyncMock(return_value=[])
        self.ib.reqPositionsAsync=AsyncMock(return_value=[])
        self.cash=NS(account=self.account,tag="SettledCash",currency="USD",value="300")
        self.ib.reqAccountSummaryAsync=AsyncMock()
        self.ib.accountSummaryAsync=AsyncMock(return_value=[self.cash])
        self.ib.whatIfOrderAsync=AsyncMock(return_value=OrderState(commissionAndFees=Decimal(1),commissionCurrency="USD"))
        self.ib.placeOrder.return_value=NS(orderStatus=NS(status="PreSubmitted",permId=2121),
                                            order=NS(orderId=88,permId=2121))

    def prepare(self,**kwargs):
        result=q.prepare(q.Request(**{**BASE,**kwargs}),STOCK)
        return q.pending(result["ref"])

    def execute(self,p,first=None,last=None):
        confirm=f"LIVE 1000 {p.ref}" if p.mode=="LIVE" else p.mode
        replies=iter([confirm if first is None else first,runner.challenge(p,self.account) if last is None else last])
        with redirect_stdout(io.StringIO()):
            return asyncio.run(runner.run(p.ref,lambda msg:next(replies)))

    def test_calendar_short_sessions_and_dst(self):
        self.assertEqual(q.sessions(NOW)[0]["open"],OPEN)
        self.assertEqual(q.local_time(OPEN,q.AU),"2026-12-29 01:30 AEDT")
        self.assertEqual(q.local_time(ts("2026-07-06 13:30"),q.AU),"2026-07-06 23:30 AEST")
        self.assertEqual(q.local_time(ts("2026-03-16 13:30"),q.AU),"2026-03-17 00:30 AEDT")
        early=q.sessions(ts("2026-12-24 08:00"))[0]
        self.assertTrue(early["early"])
        self.assertEqual(early["close"],ts("2026-12-24 18:00"))
        with self.assertRaises(Problem):
            q.validate_window(q.Request(**{**BASE,"start":early["open"],"end":early["close"]+60}),
                              ts("2026-12-24 08:00"))

    def test_invalid_schedules(self):
        for changes in [dict(start=OPEN-60),dict(end=CLOSE+60),dict(end=OPEN),dict(start=OPEN+1),
                        dict(start=OPEN-86400,end=CLOSE-86400),dict(conid=2),dict(end=CLOSE+86400)]:
            with self.assertRaises(Problem):
                self.prepare(**changes)
        for changes in [dict(price="0"),dict(qty=True),dict(price=1.1),dict(action="SHORT"),
                        dict(transmit=True),dict(outsideRth=True),dict(start=float(OPEN)),dict(mode="auto")]:
            with self.assertRaises(ValidationError):
                self.prepare(**changes)
        self.assertFalse(q.DB.exists())

    def test_dry_run_and_web_have_no_submission(self):
        headers={"Origin":ibkr.ORIGIN,"x-desk-key":server.TOKEN}
        with patch.object(server,"watched",return_value=["TEST"]),patch.object(market,"load",return_value=STOCK):
            api=TestClient(server.app,base_url=ibkr.ORIGIN)
            url="/api/schedules/"
            self.assertEqual(api.post(url+"draft",json=BASE).status_code,403)
            dry=api.post(url+"draft",json={**BASE,"mode":"DRY"},headers=headers).json()
            self.assertEqual(dry["state"],"Rehearsal")
            self.assertFalse(q.DB.exists())
            self.assertEqual(dry["gat"],"20261228-14:30:00")
            self.assertIsNone(dry["ref"])
            result=api.post(url+"draft",json=BASE,headers=headers).json()
            self.assertEqual(result["state"],"Draft")
            self.assertEqual(api.get("/api/schedules").json()["plans"][0]["ref"],result["ref"])
            for name in ("send","approve","execute","transmit","place","claim"):
                self.assertEqual(api.post(url+name,json=BASE,headers=headers).status_code,404)
            self.assertEqual(api.post(url+"discard/"+result["ref"],headers=headers).status_code,200)
            self.assertEqual(q.recent()[0]["state"],"Discarded")
        self.ib.connectAsync.assert_not_called()
        self.ib.placeOrder.assert_not_called()

    def test_conflicting_draft_and_invalidation(self):
        p=self.prepare()
        with self.assertRaises(Problem):
            self.prepare(qty=4,start=OPEN+60)
        q.discard(p.ref)
        with self.assertRaises(Problem):
            self.execute(p)
        self.assertNotEqual(p.ref,self.prepare().ref)
        self.ib.connectAsync.assert_not_called()

    def test_expiration_before_connection(self):
        p=self.prepare()
        with patch.object(q.time,"time",return_value=NOW+q.TTL):
            with self.assertRaises(Problem):
                self.execute(p)
            self.assertEqual(q.recent()[0]["state"],"Expired")
        self.ib.connectAsync.assert_not_called()

    def test_live_exact_schedule(self):
        p=self.prepare()
        self.assertEqual(self.execute(p),"PreSubmitted")
        self.assertEqual(self.ib.connectAsync.await_args.args,("127.0.0.1",7496))
        self.assertEqual(self.ib.connectAsync.await_args.kwargs["fetchFields"],ibkr.StartupFetch(0))
        self.assertTrue(self.ib.whatIfOrderAsync.await_args.args[1].whatIf)
        self.assertEqual(self.ib.reqAccountSummaryAsync.await_count,2)
        self.ib.placeOrder.assert_called_once()
        stk,order=self.ib.placeOrder.call_args.args
        self.assertEqual((stk.secType,stk.conId,stk.currency,stk.exchange),("STK",STOCK["conid"],"USD","SMART"))
        self.assertEqual((order.account,order.action,order.totalQuantity,order.lmtPrice),
                         (self.account,"BUY",Decimal(3),Decimal("12.34")))
        self.assertEqual((order.orderType,order.tif,order.goodAfterTime,order.goodTillDate),
                         ("LMT","GTD","20261228-14:30:00","20261228-21:00:00"))
        self.assertFalse(order.whatIf)
        self.assertFalse(order.outsideRth)
        self.assertTrue(order.transmit)
        self.assertEqual(q.recent()[0]["permId"],2121)
        self.assertNotIn(self.account,str(q.recent()))
        with self.assertRaises(Problem):
            self.execute(p)
        with self.assertRaises(Problem):
            q.discard(p.ref)
        self.ib.placeOrder.assert_called_once()

    def test_paper_separate_sell(self):
        self.account="DU123456"
        self.ib.managedAccounts.return_value=[self.account]
        self.ib.reqPositionsAsync.return_value=[NS(account=self.account,contract=NS(conId=STOCK["conid"]),position=3)]
        self.assertEqual(self.execute(self.prepare(mode="PAPER",action="SELL")),"PreSubmitted")
        self.assertEqual(self.ib.connectAsync.await_args.args,("127.0.0.1",7497))
        self.ib.accountSummaryAsync.assert_not_called()
        self.assertEqual(self.ib.placeOrder.call_args.args[1].action,"SELL")

    def test_ibkr_encoder_without_transport(self):
        p=self.prepare(mode="PAPER")
        for preview in (True,False):
            order=runner.order_for(p,"DU123456",preview=preview)
            packet=createPlaceOrderRequestProto(7,runner.contract_for(p),order)
            decoded=type(packet).FromString(packet.SerializeToString()).order
            self.assertEqual((decoded.goodAfterTime,decoded.goodTillDate),
                             ("20261228-14:30:00","20261228-21:00:00"))
            self.assertEqual((decoded.tif,decoded.orderType,decoded.totalQuantity),("GTD","LMT","3"))
            self.assertEqual(decoded.whatIf,preview)
            self.assertFalse(decoded.outsideRth)
            self.assertTrue(decoded.transmit)
        self.ib.connectAsync.assert_not_called()
        self.ib.placeOrder.assert_not_called()

    def test_decline_twice(self):
        p=self.prepare()
        with self.assertRaises(Problem):
            self.execute(p,first="")
        self.ib.connectAsync.assert_not_called()
        with self.assertRaises(Problem):
            self.execute(p,last="YES")
        self.ib.whatIfOrderAsync.assert_awaited_once()
        self.ib.placeOrder.assert_not_called()

    def test_bad_account_and_skew(self):
        p=self.prepare()
        for ids in ([],["U0000"],["DU123456"],["U111","U222"]):
            self.ib.managedAccounts.return_value=ids
            with self.assertRaises(Problem):
                self.execute(p)
        self.ib.managedAccounts.return_value=[self.account]
        self.ib.reqCurrentTimeAsync.return_value=datetime.fromtimestamp(NOW+120,timezone.utc)
        with self.assertRaises(Problem):
            self.execute(p)
        self.ib.reqAllOpenOrdersAsync.assert_not_called()
        self.ib.whatIfOrderAsync.assert_not_called()
        self.ib.placeOrder.assert_not_called()

    def test_no_short(self):
        with self.assertRaises(Problem):
            self.execute(self.prepare(action="SELL"))
        self.ib.whatIfOrderAsync.assert_not_called()
        self.ib.placeOrder.assert_not_called()

    def test_cash_and_final_position_race(self):
        p=self.prepare()
        self.cash.value="37.02"
        with self.assertRaises(Problem):
            self.execute(p)
        self.cash.value="100"
        self.ib.reqAllOpenOrdersAsync.side_effect=[[],[NS(contract=NS(conId=p.conid),order=NS(orderRef="o",action="BUY"))]]
        with self.assertRaises(Problem):
            self.execute(p)
        self.ib.placeOrder.assert_not_called()

    def test_preflight_warning(self):
        self.ib.whatIfOrderAsync.return_value.warningText="please check"
        with self.assertRaises(Problem):
            self.execute(self.prepare())
        self.ib.placeOrder.assert_not_called()

    def test_revoke_while_confirming(self):
        p=self.prepare()
        def revoke(msg):
            if msg.startswith("输入"):
                return f"LIVE 1000 {p.ref}"
            q.discard(p.ref)
            return runner.challenge(p,self.account)
        with self.assertRaises(Problem),redirect_stdout(io.StringIO()):
            asyncio.run(runner.run(p.ref,revoke))
        self.ib.placeOrder.assert_not_called()

    def test_unknown_and_replay(self):
        p=self.prepare()
        self.ib.placeOrder.side_effect=OSError("network")
        self.assertEqual(self.execute(p),"Unknown")
        self.assertEqual(q.recent()[0]["state"],"Unknown")
        with self.assertRaises(Problem):
            self.execute(p)
        with self.assertRaises(Problem):
            self.prepare()
        self.ib.placeOrder.assert_called_once()

    def test_only_one_claim(self):
        p=self.prepare()
        def once(_):
            try:
                q.claim(p)
                return True
            except Problem:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(once,[0,1])),1)
        self.assertEqual(q.recent()[0]["state"],"Unknown")

    def test_immediate_sell(self):
        with patch.object(q.time,"time",return_value=OPEN+60):
            self.ib.reqCurrentTimeAsync.return_value=datetime.fromtimestamp(OPEN+60,timezone.utc)
            self.ib.reqPositionsAsync.return_value=[NS(account=self.account,contract=NS(conId=STOCK["conid"]),position=3)]
            req=q.tickets.Draft(mode="LIVE",action="SELL",symbol="TEST",qty=3,price="3000")
            p=q.pending(q.immediate(req,STOCK)["ref"])
            self.assertEqual(self.execute(p),"PreSubmitted")
            order=self.ib.placeOrder.call_args.args[1]
            self.assertEqual((order.action,order.tif,order.goodAfterTime,order.goodTillDate),("SELL","DAY","",""))
            self.assertFalse(q.live_limits.info()["active"])

    def test_not_authorized_by_cap(self):
        with self.assertRaises(Problem):
            self.prepare(qty=1000)
        p=self.prepare()
        with self.assertRaises(Problem):
            self.execute(p,first="LIVE")
        self.ib.connectAsync.assert_not_called()
        self.assertFalse(q.live_limits.info()["active"])

    def test_lock_during_authorization(self):
        p=self.prepare()
        def stop(msg):
            if msg.startswith("输入"):
                return f"LIVE 1000 {p.ref}"
            q.live_limits.lock()
            return runner.challenge(p,self.account)
        with self.assertRaises(Problem),redirect_stdout(io.StringIO()):
            asyncio.run(runner.run(p.ref,stop))
        self.ib.placeOrder.assert_not_called()
        self.assertFalse(q.live_limits.info()["active"])
