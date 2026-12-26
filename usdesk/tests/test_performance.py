"""Synthetic fills only. No market data requests, user ledger or model required."""
from datetime import date
from decimal import Decimal as D
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from usdesk import market as m, robot, performance as p, live_limits as limits


class ReturnTests(unittest.TestCase):
    days=[d.isoformat() for d in m.DAYS if d.year==2025][:50]

    def setUp(self):
        self.market={day:D(100+i) for i,day in enumerate(self.days)}
        self.px={"ABC":dict(self.market)}

    def fill(self,i,side,shares,price):
        return (m.DAYS[date.fromisoformat(self.days[i])][0],"ABC",side,D(shares),D(price))

    def compute(self,rows,caps=((0,1000),),n=4,period="all",indices=None):
        return p.calculate(rows,caps,self.days[:n],self.px,indices if indices is not None else {"SPX":self.market},period)

    def test_empty_and_unfinished(self):
        for fills in ([],[self.fill(4,"buy",1,90)]):
            r=self.compute(fills)
            self.assertIsNone(r["rate"])
            self.assertIsNone(r["winRate"])
            self.assertIsNone(r["drawdown"])
            self.assertEqual(len(r["rows"]),0)
            self.assertEqual(r["pending"],len(fills))
            self.assertTrue(all(x["strategy"] is None for x in r["curve"]))

    def test_daily_equity_loss_drawdown_and_benchmark(self):
        self.px["ABC"][self.days[1]]=D(110)
        self.px["ABC"][self.days[2]]=D(88)
        r=self.compute([self.fill(1,"buy",10,100),self.fill(3,"sell",10,103)])
        self.assertEqual([i["pnl"] for i in r["rows"]],[150,-220,100])
        self.assertEqual((r["profit"],r["rate"],r["market"],r["excess"]),(30,3,3,0))
        self.assertEqual(r["curve"][0]["strategy"],0)
        self.assertEqual((r["drawdown"],r["closed"],r["winRate"]),(20,1,100))

    def test_partial_sells_one_completed_position(self):
        fills=[self.fill(1,"buy",2,100),self.fill(1,"buy",2,120),self.fill(2,"sell",1,140)]
        self.assertEqual(self.compute(fills)["closed"],0)
        r=self.compute(fills+[self.fill(3,"sell",3,90)])
        self.assertEqual((r["profit"],r["closed"],r["winRate"]),(-30,1,0))
        self.assertEqual(r["recent"]["mean"],-6.8182)

    def test_cap_adjustment_is_not_pnl(self):
        stamp=m.DAYS[date.fromisoformat(self.days[2])][0]
        caps=[(0,1000),(stamp,2000)]
        r=self.compute([self.fill(1,"buy",10,101),self.fill(2,"sell",10,111)],caps)
        self.assertEqual((r["profit"],r["rate"],r["rows"][0]["equity"]),(100,5,2100))

    def test_missing_price_not_fabricated(self):
        del self.px["ABC"][self.days[2]]
        r=self.compute([self.fill(1,"buy",1,101)])
        self.assertEqual(r["missing"]["symbols"],["ABC"])
        self.assertEqual(len(r["rows"]),1)
        with self.assertRaises(m.Problem):
            self.compute([self.fill(1,"sell",1,100)])

    def test_benchmark_fallback_never_splices(self):
        for series,expected in (({"SPX":{self.days[0]:D(5000)},"SPY":self.market},"SPY"),({},None)):
            r=self.compute([self.fill(1,"buy",1,100)],indices=series)
            self.assertEqual(r["benchmark"],expected)
            self.assertEqual(r["excess"] is None,not expected)

    def test_rebased_window_and_learning_split(self):
        trades=[]
        for i in range(1,41):
            trades.extend([self.fill(i,"buy",1,100),self.fill(i,"sell",1,99 if i<=20 else 102)])
        r=self.compute(trades,n=41,period="month")
        self.assertEqual((len(r["rows"]),r["closed"],r["profit"]),(21,21,39))
        self.assertEqual(r["prior"]["mean"],-1)
        self.assertEqual(r["recent"]["mean"],2)
        self.assertEqual(r["recent"]["winRate"],100)
        self.assertEqual(r["curve"][0]["strategy"],0)

    def test_only_ai_executions_not_other_accounts_or_receipts(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(limits,"DB",Path(tmp)/"mock.db"):
            sim=robot.new()
            sim["book"]["trades"]=[dict(time=1,symbol="A",side="reject")]
            self.assertFalse(p.ledger(sim,"sim")[0])
            self.assertFalse(p.ledger(sim,"live")[0])
            self.assertFalse(limits.DB.exists())
            with limits.transaction() as db:
                db.execute("CREATE TABLE desk_executions(stamp,ref,side,qty,price)")
                for ref,scope in (("x","AI"),("y","Manual"),("z","AI")):
                    db.execute("INSERT INTO exposure(ref,symbol,scope,conid) VALUES(?,?,?,?)",(ref,"ABC",scope,11))
                db.executemany("INSERT INTO desk_executions VALUES(?,?,?,?,?)",[(10,"x","BUY","1","200"),(20,"y","BUY","3","200")])
            live=p.ledger(sim,"live")[0]
            self.assertEqual(live,[(10,"ABC","buy",D(1),D(200))])
            with self.assertRaises(m.Problem):
                p.ledger(sim,"manual")

    def test_limits_timeline_persists_first_and_current_value(self):
        sim=robot.new()
        robot.configure(sim,robot.Settings(cap=5600))
        self.assertEqual([r[1] for r in p.ledger(sim,"sim")[1]],[5000,5600])
        with tempfile.TemporaryDirectory() as tmp, patch.object(limits,"DB",Path(tmp)/"mock.db"):
            from types import SimpleNamespace
            limits.configure(SimpleNamespace(cap=1500,revision=None,protection=None))
            self.assertEqual([r[1] for r in p.ledger(sim,"live")[1]],[limits.DEFAULT,1500])
