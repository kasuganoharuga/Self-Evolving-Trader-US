"""Locked real-money path: test data, fake account, local scratch DB, no TWS or Claude."""
import asyncio
from contextlib import redirect_stdout
from copy import deepcopy
from ib_async._proto.orders import createPlaceOrderRequestProto
from datetime import datetime,timezone
from decimal import Decimal
import io
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import Mock,AsyncMock,patch

from fastapi.testclient import TestClient
from ib_async import OrderState
from usdesk import live_limits as limits,live_ai as ai,market as m,schedules as q,server,ibkr,robot
from usdesk.market import Problem

NOW=int(datetime(2026,12,28,10,22,tzinfo=m.NY).timestamp())
DAY="2026-12-28"
ACCT="U123456"
ITEM=dict(symbol="TEST",conid=1234,venue="NASDAQ",price=100.,atr=.5,asof=m.last_due(NOW)+1800)


def position(n=1,con=1234,price=100):
    return NS(position=n,account=ACCT,avgCost=price,contract=NS(symbol="TEST",conId=con,currency="USD",secType="STK"))


class Safety(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.enterContext(patch.object(limits,"DB",Path(d.name)/"policy.db"))
        self.enterContext(patch.object(q,"DB",Path(d.name)/"drafts.db"))
        self.enterContext(patch.object(ai.time,"time",return_value=NOW))
        self.enterContext(patch.object(ai,"IB",side_effect=AssertionError("network forbidden")))
        self.enterContext(patch.object(ai.selection,"evaluate",side_effect=AssertionError("network forbidden")))
        self.p=q.Plan(mode="LIVE",action="BUY",qty=2,price="100.00",symbol="TEST",conid=1234,
                      start=NOW,end=NOW+400,ref="S0011223344",venue="NASDAQ",created=NOW,immediate=True)

    def test_closed_by_default_and_reject_unlock(self):
        self.assertFalse(limits.info()["active"])
        self.assertEqual(limits.info()["cap"],1000)
        with self.assertRaises(Problem),redirect_stdout(io.StringIO()):
            asyncio.run(ai.run_session(lambda msg:""))
        ai.IB.assert_not_called()
        self.assertFalse(limits.info()["active"])
        with self.assertRaises(Problem):
            limits.checked(None,"AI")
        c=TestClient(server.app,base_url=ibkr.ORIGIN)
        h={"Origin":ibkr.ORIGIN,"x-desk-key":server.TOKEN}
        for path in ("enable","send","unlock","start","ai","submit"):
            self.assertEqual(c.post("/api/live/"+path,json={"confirm":True},headers=h).status_code,404)
        self.assertEqual(c.post("/api/live/budget",json={"cap":2000,"enabled":True},headers=h).status_code,400)
        self.assertFalse(limits.info()["active"])

    def test_cap_and_held_cost(self):
        with limits.permit(self.p.ref,0,NOW+200) as key:
            self.assertTrue(limits.info()["active"])
            with self.assertRaises(Problem):
                limits.configure(limits.Budget(cap=2000))
            with self.assertRaises(Problem):
                limits.preview(self.p,key,self.p.ref,ACCT,[position(8)],Decimal(1))
            limits.reserve(self.p,key,self.p.ref,ACCT,[position(2)],Decimal(1))
            with limits.sending(self.p,key,self.p.ref):
                pass
            with self.assertRaises(Problem):
                with limits.sending(self.p,key,self.p.ref):
                    self.fail()
            limits.record(self.p,"Submitted",123)
        other=self.p.model_copy(update={"ref":"S1122334455","qty":8})
        with limits.permit(other.ref,0,NOW+200) as key:
            with self.assertRaises(Problem):
                limits.preview(other,key,other.ref,ACCT,[],Decimal(1))
        self.assertFalse(limits.info()["active"])

    def test_revocation_and_expiry(self):
        with limits.permit("AI",0,NOW+100) as key:
            self.assertEqual(limits.checked(key,"AI"),1000)
            with self.assertRaises(Problem):
                limits.checked(key,self.p.ref)
            limits.lock()
            with self.assertRaises(Problem):
                limits.checked(key,"AI")
        with limits.permit("AI",limits.info()["revision"],NOW+10) as key:
            with patch.object(ai.time,"time",return_value=NOW+11),self.assertRaises(Problem):
                limits.checked(key,"AI")

    def test_lock_during_quote_prevents_analysis(self):
        ib=Mock()
        ib.isConnected.return_value=True
        ib.managedAccounts.return_value=[ACCT]
        async def lock_during_quote(*args):
            limits.lock()
            return Decimal("99.99"),Decimal("100")
        with (limits.permit("AI",0,NOW+100) as key,
              patch.object(ai,"inventory",new=AsyncMock(return_value={})),
              patch.object(ai,"inputs",return_value=["TEST"]),
              patch.object(ai.selection,"collect",return_value=({"TEST":ITEM},[],[])),
              patch.object(ai.selection,"features",return_value=ITEM),
              patch.object(ai,"prices",side_effect=lock_during_quote) as quote,
              patch.object(ai,"allocate_call") as allocate):
            with self.assertRaises(Problem):
                asyncio.run(ai.scan(ib,key,ACCT,DAY,robot.Settings(cap=1000),m.last_due(NOW)))
            quote.assert_awaited_once()
            allocate.assert_not_called()
            ai.selection.evaluate.assert_not_called()
            ib.placeOrder.assert_not_called()

    def test_delayed_stale_and_wide_quotes(self):
        dt=datetime.fromtimestamp(NOW,timezone.utc)
        row=dict(marketDataType=1,lastTimestamp=dt,time=dt,bid=99.96,ask=100.,bidSize=2,askSize=2)
        self.assertEqual(ai.quote(NS(**row),NOW),(Decimal("99.96"),Decimal(100)))
        for bad in [dict(marketDataType=3),dict(lastTimestamp=None),dict(bidSize=0),
                    dict(ask=110.),dict(bid=101.),dict(ask=float("nan"))]:
            with self.assertRaises(Problem):
                ai.quote(NS(**{**row,**bad}),NOW)
        with self.assertRaises(Problem):
            ai.quote(NS(**row),NOW+120)

    def test_inventory_requires_execution_proof(self):
        attempts=[dict(ref="SA123456789",perm=77,side="BUY",qty=2,conid=1234)]
        def fill(perm=77,ref="USDeskSA123456789",eid="a"):
            return NS(contract=position().contract,execution=NS(permId=perm,orderRef=ref,shares=2,
                      side="BOT",acctNumber=ACCT,execId=eid))
        r=dict(attempts[0],filled=0)
        ai.brackets.executions(r,[fill(),fill()],ACCT)
        for fills in ([],[fill(ref="manual")],[fill(perm=2)],[fill(),fill(ref="other",eid="b")]):
            with self.assertRaises(Problem):
                ai.brackets.executions(r,fills,ACCT)
        with self.assertRaises(Problem):
            ai.brackets.executions(dict(r,qty=4),[fill()],ACCT)

    def test_both_directions_and_caps(self):
        cfg=robot.Settings(cap=1000)
        self.assertEqual(ai.size(cfg,"BUY",ITEM,Decimal(99),Decimal(100),{})[0],2)
        self.assertEqual(ai.size(cfg,"SELL",ITEM,Decimal(99),Decimal(100),{"TEST":(1234,2)})[0],2)
        with self.assertRaises(Problem):
            ai.size(cfg,"SELL",ITEM,Decimal(99),Decimal(100),{})
        with self.assertRaises(Problem):
            ai.size(cfg,"BUY",ITEM,Decimal(103),Decimal(104),{})

    def test_block_delayed_history(self):
        with limits.permit("AI",0,NOW+600) as key,patch.object(ai,"inventory",new=AsyncMock(return_value={})), \
                patch.object(ai.selection,"collect",return_value=({"TEST":{"historyDelayed":True}},[],[])), \
                patch.object(ai,"inputs",return_value=["TEST"]):
            client=Mock()
            client.managedAccounts.return_value=[ACCT]
            with self.assertRaises(Problem):
                asyncio.run(ai.scan(client,key,ACCT,DAY,robot.Settings(cap=1000),m.last_due(NOW)))
            ai.selection.evaluate.assert_not_called()
            client.placeOrder.assert_not_called()

    def broker(self):
        ib=Mock()
        ib.isConnected.return_value=True
        ib.managedAccounts.return_value=[ACCT]
        ib.reqCurrentTimeAsync=AsyncMock(return_value=datetime.fromtimestamp(NOW,timezone.utc))
        ib.reqContractDetailsAsync=AsyncMock(return_value=[NS(contract=NS(symbol="TEST",conId=1234,
             currency="USD",secType="STK",primaryExchange="NASDAQ"))])
        ib.reqPositionsAsync=AsyncMock(return_value=[])
        ib.reqAllOpenOrdersAsync=AsyncMock(return_value=[])
        ib.reqAccountSummaryAsync=AsyncMock()
        ib.accountSummaryAsync=AsyncMock(return_value=[NS(tag="SettledCash",account=ACCT,currency="USD",value="5000")])
        ib.whatIfOrderAsync=AsyncMock(return_value=OrderState(commissionCurrency="USD",commissionAndFees=Decimal(1)))
        ib.client.getReqId.side_effect=iter([30,31,32])
        ib.reqExecutionsAsync=AsyncMock(return_value=[])
        orders=[]
        def send(contract,order):
            if order.orderId==31 and len(orders)==2:
                orders[0].serverOrder=deepcopy(order)
                return orders[0]
            order.clientId=8784
            order.permId=order.orderId+191
            buy=order.action=="BUY"
            status=NS(status="Filled" if buy else "Submitted",permId=order.permId,
                      filled=2 if buy else 0,remaining=0 if buy else 2)
            t=NS(contract=contract,order=order,orderStatus=status,serverOrder=deepcopy(order))
            if not buy:
                orders.append(t)
            return t
        ib.reqAllOpenOrdersAsync.return_value=orders
        ib.placeOrder.side_effect=send
        self.enterContext(patch.object(ai,"prices",new=AsyncMock(
                   return_value=(Decimal("99.99"),Decimal("100.00")))))
        self.enterContext(redirect_stdout(io.StringIO()))
        return ib

    def enter_trade(self,ib):
        with limits.permit("AI",limits.info()["revision"],NOW+600) as key:
            asyncio.run(ai.execute_signal(ib,key,ACCT,DAY,robot.Settings(cap=1000),ITEM,"BUY",{}))
        ib.reqPositionsAsync.return_value=[position(2)]
        return ib.reqAllOpenOrdersAsync.return_value

    def test_full_simulated_broker_path(self):
        ib=self.broker()
        self.enter_trade(ib)
        orders=[c.args[1] for c in ib.placeOrder.call_args_list]
        self.assertEqual([o.action for o in orders],["BUY","SELL","SELL"])
        self.assertEqual([o.orderType for o in orders],["LMT","LMT","STP"])
        self.assertEqual([o.transmit for o in orders],[False,False,True])
        self.assertEqual([o.tif for o in orders],["DAY","GTC","GTC"])
        self.assertEqual([o.parentId for o in orders],[0,30,30])
        self.assertEqual(orders[1].ocaGroup,orders[2].ocaGroup)
        self.assertEqual((orders[1].lmtPrice,orders[2].auxPrice),(104,98))
        for call in ib.placeOrder.call_args_list:
            contract,o=call.args
            packet=createPlaceOrderRequestProto(o.orderId,contract,o)
            proto=type(packet).FromString(packet.SerializeToString()).order
            self.assertEqual(proto.orderType,o.orderType)
            self.assertEqual(proto.transmit,o.transmit)
        with limits.permit("AI",0,NOW+600) as key:
            asyncio.run(ai.execute_signal(ib,key,ACCT,DAY,robot.Settings(cap=1000),ITEM,"SELL",{"TEST":(1234,2)}))
            changed=ib.placeOrder.call_args.args[1]
            self.assertEqual((changed.orderId,changed.permId,changed.action,changed.lmtPrice),
                             (31,222,"SELL",Decimal("99.99")))
            with self.assertRaises(Problem):
                asyncio.run(ai.execute_signal(ib,key,ACCT,DAY,robot.Settings(cap=1000),ITEM,"SELL",{"TEST":(1234,2)}))
        self.assertEqual(ib.placeOrder.call_count,4)
        ib.cancelOrder.assert_not_called()
        self.assertFalse(limits.info()["active"])

    def test_reconcile_cannot_adopt_personal_or_partial_position(self):
        ib=self.broker()
        legs=self.enter_trade(ib)
        self.assertEqual(asyncio.run(ai.inventory(ib,DAY,ACCT)),{"TEST":(1234,2)})
        self.assertEqual(asyncio.run(ai.inventory(ib,DAY,"U98765")),{})
        for pos in [position(1),position(3),position(2,price=105)]:
            ib.reqPositionsAsync.return_value=[pos]
            with self.assertRaises(Problem):
                asyncio.run(ai.inventory(ib,DAY,ACCT))
        ib.reqPositionsAsync.return_value=[position(2)]
        ib.reqAllOpenOrdersAsync.return_value=legs[:1]
        with self.assertRaises(Problem):
            asyncio.run(ai.inventory(ib,DAY,ACCT))
        ib.reqAllOpenOrdersAsync.return_value=legs
        for k,v in [("permId",777),("orderId",8),("orderRef","manual"),("clientId",0),("ocaType",0),
                    ("tif","DAY"),("outsideRth",True),("lmtPrice",150),("totalQuantity",1)]:
            with patch.object(legs[0].serverOrder,k,v),self.assertRaises(Problem):
                asyncio.run(ai.inventory(ib,DAY,ACCT))
        self.assertEqual(ib.placeOrder.call_count,3)

    def test_next_day_ai_exit_without_preceding_days_execution_report(self):
        ib=self.broker()
        self.enter_trade(ib)
        next_day=NOW+86400
        item=dict(ITEM,asof=m.last_due(next_day)+1800)
        ib.reqCurrentTimeAsync.return_value=datetime.fromtimestamp(next_day,timezone.utc)
        signal=ai.selection.Report(summary="test",picks=[ai.selection.View(id=1,action="EXIT",reason="下行")])
        with (patch.object(ai.time,"time",return_value=next_day),
              patch.object(ai.selection,"collect",return_value=({"TEST":item},[],[])),
              patch.object(ai.selection,"features",return_value=item),
              patch.object(ai,"inputs",return_value=[]),patch.object(ai.selection,"evaluate",return_value=(signal,[1,1])) as compare,
              limits.permit("AI",0,next_day+300) as key):
            asyncio.run(ai.scan(ib,key,ACCT,"2026-12-29",robot.Settings(cap=1000),m.last_due(next_day)))
            self.assertEqual(compare.call_args.kwargs["focus"],[1])
            self.assertEqual(limits.info()["brackets"][0]["status"],"Exiting")
            self.assertEqual(ib.placeOrder.call_args.args[1].orderId,31)
            self.assertEqual(ib.placeOrder.call_count,4)
            ib.cancelOrder.assert_not_called()

    def test_next_day_protect_only(self):
        ib=self.broker()
        self.enter_trade(ib)
        limits.configure(limits.Budget(cap=1000,protection=limits.Protection(overnight="protect")))
        next_day=NOW+86400
        item=dict(ITEM,asof=m.last_due(next_day)+1800)
        ib.reqCurrentTimeAsync.return_value=datetime.fromtimestamp(next_day,timezone.utc)
        with patch.object(ai.time,"time",return_value=next_day),limits.permit("AI",1,next_day+900) as key:
            with self.assertRaises(Problem):
                asyncio.run(ai.execute_signal(ib,key,ACCT,"2026-12-29",robot.Settings(cap=1000),item,"SELL",{"TEST":(1234,2)}))
        self.assertEqual(ib.placeOrder.call_count,3)
        self.assertFalse(limits.info()["unknown"])

    def test_partial_bracket_send_never_retries_or_sends_unprotected(self):
        ib=self.broker()
        actual=ib.placeOrder.side_effect
        def interrupted(contract,order):
            if order.orderId==31:
                raise OSError("disconnected")
            return actual(contract,order)
        ib.placeOrder.side_effect=interrupted
        with self.assertRaises(Problem):
            self.enter_trade(ib)
        self.assertEqual(ib.placeOrder.call_count,2)
        self.assertTrue(all(not a.args[1].transmit for a in ib.placeOrder.call_args_list))
        self.assertEqual(limits.info()["unknown"],1)
        self.assertEqual(q.recent()[0]["state"],"Unknown")
        self.assertFalse(limits.info()["active"])

    def test_bounded_window_skips_holidays(self):
        christmas=datetime(2026,12,25,10,tzinfo=m.NY).timestamp()
        first,closing=ai.authorization_window(christmas,2)
        self.assertEqual(first,DAY)
        self.assertEqual(m.et(closing).isoformat(),"2026-12-29T16:00:00-05:00")
        with self.assertRaises(Problem):
            ai.authorization_window(NOW,6)

    def test_call_limit_renews_next_session_no_replay(self):
        self.assertTrue(ai.allocate_call(DAY,NOW,1))
        self.assertFalse(ai.allocate_call(DAY,NOW,2))
        self.assertFalse(ai.allocate_call(DAY,NOW+1800,1))
        self.assertTrue(ai.allocate_call("2026-12-29",NOW+86400,1))

    def test_manual_protection_is_opt_in_and_includes_confirmation_prices(self):
        limits.configure(limits.Budget(cap=1000,protection=limits.Protection(manual="attach")))
        draft=ai.tickets.Draft(mode="LIVE",action="BUY",symbol="TEST",qty=1,price="100")
        plan=q.pending(q.immediate(draft,ITEM)["ref"])
        self.assertFalse(plan.automatic)
        self.assertEqual((plan.stop,plan.target),(9800,10400))
        self.assertIn("SL98.00 TP104.00",ai.runner.challenge(plan,ACCT))
        limits.configure(limits.Budget(cap=1000,protection=limits.Protection(manual="plain")))
        with limits.permit(plan.ref,2,NOW+250) as key,self.assertRaises(Problem):
            limits.preview(plan,key,plan.ref,ACCT,[],Decimal(1))
        ai.IB.assert_not_called()

    def test_settings_do_not_start_session(self):
        limits.configure(limits.Budget(cap=700,protection=limits.Protection(stopPct=3,targetPct=5,sessions=3)))
        self.assertFalse(limits.info()["active"])
        self.assertEqual(limits.info()["protection"]["sessions"],3)
        with self.assertRaises(Problem):
            limits.configure(limits.Budget(cap=700,revision=0))
        self.assertEqual(limits.info()["cap"],700)
        self.assertEqual(ai.size(robot.Settings(cap=1000),"BUY",ITEM,Decimal(99),Decimal(100),
                                 {},limits.Protection(stopPct=3))[0],1)
        ai.IB.assert_not_called()
