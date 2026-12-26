import asyncio
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, AsyncMock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from usdesk import review as r, ibkr, tickets as t, server
from usdesk.market import Problem

DOC={"symbol":"TEST","conid":456,"venue":"NASDAQ"}


class OrderTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target=patch.object(t,"FOLDER",Path(tmp.name))
        target.start()
        self.addCleanup(target.stop)
        self.req=t.Draft(mode="PAPER",symbol="TEST",qty=2,price="19.5",action="BUY")
        self.ticket=t.read(t.prepare(self.req,DOC)["ref"])
        self.account="DU999999"
        self.cash=NS(account=self.account,tag="CashBalance",currency="USD",value="1000")
        self.ib=Mock()
        self.ib.managedAccounts.return_value=[self.account]
        self.ib.isConnected.return_value=True
        self.ib.reqContractDetailsAsync=AsyncMock(return_value=[
            NS(contract=NS(conId=456,symbol="TEST",primaryExchange="NASDAQ",secType="STK",currency="USD"))])
        self.ib.reqAllOpenOrdersAsync=AsyncMock(return_value=[])
        self.ib.reqPositionsAsync=AsyncMock(return_value=[])
        self.ib.accountSummaryAsync=AsyncMock(return_value=[self.cash])
        self.ib.whatIfOrderAsync=AsyncMock(return_value=NS(commissionAndFees=1,commissionCurrency="USD",
            whatIfErrorCode=0,whatIfErrorString="",warningText="",rejectReason="",status="PreSubmitted"))
        self.ib.placeOrder.return_value=NS(order=NS(orderId=123),orderStatus=NS(status="Submitted",filled=0))
        self.accept=lambda msg:'PAPER BUY TEST 2 19.50 9999 '+self.ticket.ref

    def review(self,ask):
        with redirect_stdout(io.StringIO()):
            return asyncio.run(r.review(self.ib,self.ticket,ask))

    def test_reject_malformed(self):
        for kw in [dict(qty=-3),dict(qty=True),dict(qty=1.5),dict(symbol="=GOOG"),dict(price="19.123"),
                   dict(price="0"),dict(mode="live"),dict(transmit=True),dict(action="SHORT")]:
            with self.assertRaises(ValidationError):
                t.Draft.model_validate({**self.req.model_dump(),**kw})

    def test_no_send_endpoint(self):
        with patch.object(server,"watched",return_value=["TEST"]),patch.object(server.m,"load",return_value=DOC):
            api=TestClient(server.app,base_url=ibkr.ORIGIN)
            headers={"Origin":ibkr.ORIGIN,"x-desk-key":server.TOKEN}
            for method,code in [("review",200),("basket",200),("transmit",400),("send",400)]:
                res=api.post("/api/ticket/"+method,json=self.req.model_dump(),headers=headers)
                self.assertEqual(res.status_code,code)
            self.ib.placeOrder.assert_not_called()

    def test_account_guards(self):
        for mode,ids in [("LIVE",[self.account]),("PAPER",["U123456"]),("LIVE",["U12345","U12367"]),
                         ("LIVE",[]),("LIVE",["U1234X"])]:
            with self.assertRaises(Problem):
                r.verify_account(ids,mode)
        self.assertEqual(r.verify_account(["U123456"],"LIVE"),"U123456")

    def test_live_review_rejected_before_connection(self):
        with self.assertRaises(Problem):
            t.prepare(self.req.model_copy(update={"mode":"LIVE"}),DOC)
        old=self.ticket.model_copy(update={"mode":"LIVE"})
        with self.assertRaises(Problem):
            asyncio.run(r.review(self.ib,old,self.accept))
        self.ib.managedAccounts.assert_not_called()
        self.ib.whatIfOrderAsync.assert_not_called()
        self.ib.placeOrder.assert_not_called()
        self.assertNotIn("LIVE",r.PORT)

    def test_missing_approval(self):
        with self.assertRaises(Problem):
            self.review(lambda message:"")
        self.assertTrue(self.ib.whatIfOrderAsync.await_args.args[1].whatIf)
        self.ib.placeOrder.assert_not_called()

    def test_exact_confirmation(self):
        self.assertEqual(self.review(self.accept),"Submitted")
        self.ib.placeOrder.assert_called_once()
        order=self.ib.placeOrder.call_args.args[1]
        self.assertEqual((order.action,order.tif,order.orderType,order.lmtPrice,order.totalQuantity),
            ("BUY","DAY","LMT",19.5,2))
        self.assertFalse(order.whatIf)
        self.assertFalse(order.outsideRth)
        self.assertEqual(order.account,self.account)
        with self.assertRaises(Problem):
            t.read(self.ticket.ref)

    def test_unknown_result_never_replayed(self):
        self.ib.placeOrder.side_effect=OSError()
        self.assertEqual(self.review(self.accept),"Unknown")
        with self.assertRaises(Problem):
            self.review(self.accept)
        self.ib.placeOrder.assert_called_once()

    def test_paper_never_hits_live_account(self):
        self.ib.managedAccounts.return_value=["U999999"]
        with self.assertRaises(Problem):
            self.review(self.accept)
        self.ib.placeOrder.assert_not_called()
        self.ib.whatIfOrderAsync.assert_not_called()

    def test_demo_is_isolated(self):
        with self.assertRaises(Problem):
            r.verify_account(["DU000"],"PAPER")
        with self.assertRaises(Problem):
            server.store_doc("TEST",{"source":"TWS Demo"},None)

    def test_reject_warning(self):
        self.ib.whatIfOrderAsync.return_value.warningText="review"
        with self.assertRaises(Problem):
            self.review(self.accept)
        self.ib.placeOrder.assert_not_called()

    def test_position_and_cash(self):
        def funds(ticket):
            r.verify_funds(ticket,self.account,[],[],[self.cash],Decimal("1"))
        self.cash.value="40"
        with self.assertRaises(Problem):
            funds(self.ticket)
        self.cash.value="10000"
        with self.assertRaises(Problem):
            funds(self.ticket.model_copy(update={"action":"SELL"}))
        self.cash.currency="AUD"
        with self.assertRaises(Problem):
            funds(self.ticket)

    def test_recheck_pending(self):
        self.ib.reqAllOpenOrdersAsync.side_effect=[[],[NS(order=NS(orderRef="X",action="BUY"),contract=NS(conId=456))]]
        with self.assertRaises(Problem):
            self.review(self.accept)
        self.ib.placeOrder.assert_not_called()

    def test_expired_closed_and_reused(self):
        with self.assertRaises(Problem):
            r.verify_window(self.ticket.model_copy(update=dict(mode="LIVE")))
        with patch.object(t.time,"time",return_value=self.ticket.created+301):
            with self.assertRaises(Problem):
                t.read(self.ticket.ref)
        t.consume(self.ticket)
        with self.assertRaises(Problem):
            t.consume(self.ticket)

    def test_basket(self):
        row,=list(csv.DictReader(io.StringIO(t.basket(self.req,DOC)["csv"])))
        self.assertEqual(row["Symbol"],"TEST")
        self.assertEqual(row["SecType"],"STK")
        self.assertEqual(row["Exchange"],"SMART/NASDAQ")
        self.assertEqual(row["LmtPrice"],"19.50")
        self.assertEqual(row["OutsideRth"],"FALSE")
        self.assertEqual(row["TimeInForce"],"DAY")
        self.assertNotIn("Account",row)


class FeedTests(unittest.TestCase):
    def test_persist_only_port(self):
        with tempfile.TemporaryDirectory() as td:
            sw=ibkr.Switch()
            sw.path=Path(td)/"port"
            sw.enable(7497)
            sw.forget()
            sw.restore()
            self.assertEqual(sw.port,7497)
            self.assertFalse(sw.connected())
            self.assertEqual(sw.path.read_text().strip(),"7497")
            sw.forget(persist=True)
            sw.restore()
            self.assertIsNone(sw.port)
            with self.assertRaises(Problem):
                sw.enable(4001)

    def test_quote_types(self):
        ticker=NS(time=None,last=100,marketDataType=3)
        self.assertEqual(ibkr.quote(ticker)["kind"],"延迟")
        ticker.last=float("nan")
        self.assertIsNone(ibkr.quote(ticker))

    def test_stream_no_charged_snapshots(self):
        sw=ibkr.Switch()
        sw.enable(7497,persist=False)
        broker=Mock()
        broker.isConnected.side_effect=[True,False]
        broker.reqMktData.return_value=NS(last=10,time=None,marketDataType=1)
        with patch.object(ibkr,"login",sw),patch.object(asyncio,"sleep",new=AsyncMock()):
            asyncio.run(ibkr.quotes_loop(NS(_broker=broker),NS(is_set=lambda:False),
                                    lambda:{"TEST":9999},sw.generation))
            self.assertTrue(sw.connected())
            self.assertEqual(sw.quotes["TEST"]["price"],10)
            self.assertFalse(broker.reqMktData.call_args.kwargs["regulatorySnapshot"])
            broker.placeOrder.assert_not_called()
