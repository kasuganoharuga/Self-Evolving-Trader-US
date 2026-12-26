"""Read-only projections from synthetic local ledgers. No IB or model connections."""
from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest
from unittest.mock import patch

from usdesk import broker_history, live_limits, journal, robot, paper, market as m


class Journal(unittest.TestCase):
    stamp=1767047400
    ref="S0123456789"

    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.enterContext(patch.object(live_limits,"DB",self.root/"mock.db"))
        self.sim=robot.new()
        self.manual=paper.blank()

    def get(self,section,**options):
        return journal.page(self.sim,self.manual,self.root,section,**options)

    def order(self):
        with live_limits.transaction() as db:
            db.execute("""INSERT INTO exposure
                VALUES(?, '2025-12-29','AI',123,'XYZ','BUY',3,30500,'Submitted',?,0,77)""",
                (self.ref,self.stamp))

    def fill(self,eid="x.01.01",qty=1,price=100,**kw):
        e=dict(permId=77,execId=eid,orderRef="USDesk"+self.ref,acctNumber="U000001",shares=qty,side="BOT",price=price)
        return NS(execution=NS(**{**e,**kw}),contract=NS(secType="STK",symbol="XYZ",currency="USD",conId=123),
                  time=datetime.fromtimestamp(self.stamp,timezone.utc))

    def test_pending_is_not_a_fill(self):
        self.order()
        report=self.get("live")
        self.assertEqual(report["totals"]["liveBuys"],0)
        self.assertEqual(report["rows"][0]["kind"],"receipt")
        self.assertEqual(self.get("live",mode="buy")["total"],0)

    def test_only_matched_fills_without_secrets(self):
        self.order()
        account="U000001"
        broker_history.observe([self.fill(acctNumber="U000002"),self.fill(permId=9),
                                self.fill(orderRef="manual"),self.fill(qty=10),self.fill(side="SLD")],account)
        self.assertFalse(self.get("live",mode="fill")["rows"])
        broker_history.observe([self.fill(),self.fill(),self.fill("x.02.01",qty=2)],account)
        broker_history.observe([self.fill("x.01.02",price=99),self.fill()],account)
        report=self.get("live",mode="buy")
        self.assertEqual(report["total"],2)
        self.assertEqual(sorted(x["price"] for x in report["rows"]),["100","99"])
        for value in (account,"x.01.02",self.ref,"permId","secret"):
            self.assertNotIn(value,json.dumps(report))

    def test_simulated_and_manual_do_not_leak_into_real(self):
        self.sim["history"]=[dict(at=self.stamp,manual=True,picks=[
            dict(symbol="XYZ",action="BUY",reason="test reason",oid=1)],symbols=["XYZ"])]
        self.sim["book"]["trades"]=[dict(time=self.stamp,side="buy",qty=1,price=10000,
                                         pnl=0,reason="sim",symbol="XYZ",oid=1)]
        self.manual["orders"]=[dict(symbol="XYZ",id=1,after=self.stamp,side="buy",qty=2,limit=10000)]
        report=self.get("sim")
        self.assertEqual(report["totals"]["aiBuys"],1)
        self.assertEqual(report["totals"]["pending"],1)
        self.assertEqual(report["rows"][0]["why"],"")
        self.assertEqual(report["rows"][1]["why"],"test reason")
        self.assertEqual(self.get("live")["total"],0)
        self.assertFalse(live_limits.DB.exists())

    def test_history_includes_archived_and_new_york_date(self):
        stamp=int(datetime(2026,1,2,2,tzinfo=timezone.utc).timestamp())
        row=dict(symbol="TEST",known=stamp,result=-1,source="模拟平仓",reason="entry",
                 short=[42,1],labels=dict(mfe_R=1.23,entry=100),features=dict(raw="private"))
        self.sim["archive"]=[row]
        self.sim["cards"]=[dict(row,symbol="OTHER",known=stamp+i) for i in range(14)]
        self.assertEqual(self.get("cards",number=2)["total"],15)
        record=self.get("cards",symbol="te",mode="archived",start="2026-01-01",end="2026-01-01")["rows"][0]
        self.assertTrue(record["archived"])
        self.assertNotIn("features",record)
        self.assertEqual(record["labels"],{"mfe_R":1.23})
        self.assertFalse(self.get("cards",mode="profit")["rows"])
        with self.assertRaises(m.Problem):
            self.get("cards",start="2026-01-05",end="2026-01-01")

    def test_live_proposal_is_separate_from_live_fill(self):
        report=NS(summary="test",picks=[NS(action="BUY",reason="sample",id=1)])
        broker_history.decision("claude-sonnet-5-6",report,[dict(symbol="XYZ")],self.stamp)
        self.assertEqual(self.get("decisions",mode="BUY")["rows"][0]["kind"],"live")
        self.assertEqual(self.get("live")["total"],0)
