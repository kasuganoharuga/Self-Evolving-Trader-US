"""No network, no production portfolio writes. Exercise the self-learning loop end to end."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from usdesk import autopilot, learning, market as m, robot, selection, research, strategy_review

DAY=datetime(2026,12,28,10,21,tzinfo=m.NY).timestamp()
FIRST=m.next_slot(DAY)
ITEM=dict(symbol="XYZ",conid=890,price=100,atr=1,asof=m.last_due(DAY)+1800,
          signal=[["上行",55,.7,.35,70,1.1,1,"升升降升降",False],["上行",51,.5,.3,60,1,2,"升降升降平",False]])


def rows():
    at=m.SLOTS.index(FIRST)
    return [dict(time=t,end=t+1800,open=100.,high=101.,low=99.5,close=100.5)
            for t in m.SLOTS[at:at+learning.HORIZON]]


def example():
    bars=rows()
    bars[1].update(high=105,low=94)
    return learning.drill(ITEM,bars,robot.Settings())


class Memory(unittest.TestCase):
    def test_historical_drill_labels_and_no_current_candle(self):
        a=example()
        self.assertEqual((a["result"],a["outcome"],a["labels"]["tb_label"]),(-1,"sl","sl"))
        self.assertEqual(a["known"],FIRST+3600)
        self.assertIsNone(learning.drill(ITEM,rows()[:-1],robot.Settings()))
        moved=rows()
        moved[0]["time"]-=1800
        self.assertIsNone(learning.drill(ITEM,moved,robot.Settings()))
        late=rows()
        late[0]["low"]=late[1]["low"]=101
        self.assertIsNone(learning.drill(ITEM,late,robot.Settings()))
        self.assertEqual(learning.drill(ITEM,rows(),robot.Settings())["outcome"],"time")

    def test_recall_excludes_future_other_period_trend_and_limits_sides(self):
        cfg=robot.Settings(cardsPerSide=1)
        d=robot.new(cfg)
        past=dict(example(),known=ITEM["asof"]-1)
        d["cards"]=[past,dict(past,result=2),dict(past,result=2.1),
                    dict(past,result=99,interval="1d"),dict(past,result=999,cycle="极速下跌"),
                    dict(past,result=55,known=ITEM["asof"])]
        self.assertEqual([x[2] for x in learning.recall(d,ITEM,cfg)],[-1,2])
        self.assertFalse(learning.recall(d,ITEM,robot.Settings(learning="off")))
        d["cards"]=[dict(past,features={})]
        self.assertFalse(learning.recall(d,ITEM,cfg))

    def test_collect_only_realized_paper_round_trip(self):
        d=robot.new()
        report=selection.Report(summary="test",picks=[selection.View(id=1,action="BUY",reason="original")])
        robot.apply(d,[ITEM],report,DAY)
        def settle(bars):
            with patch.object(m,"bars",return_value=bars):
                robot.settle(d,{"XYZ":ITEM},bars[-1]["end"]+m.BUFFER)
        bars=rows()
        settle(bars[:1])
        self.assertNotIn("cards",d)
        bars[1]["high"]=106
        settle(bars[:2])
        settle(bars[:2])
        self.assertEqual(len(d["cards"]),1)
        self.assertEqual(robot.snapshot(d,DAY)["wins"],1)
        self.assertEqual(robot.snapshot(d,DAY)["closed"],1)
        card=d["cards"][0]
        self.assertEqual((card["result"],card["source"],card["reason"]),(2,"模拟平仓","original"))
        self.assertNotIn("cards",robot.snapshot(d,DAY))

    def test_archive_is_non_destructive(self):
        d=robot.new()
        card=example()
        for i in range(45):
            learning.store(d,dict(card,known=DAY+i))
        self.assertEqual((len(d["cards"]),len(d["archive"])),(30,15))

    def test_daily_drill_no_future_context_and_unique_cursor(self):
        cfg=robot.Settings()
        t=m.SLOTS.index(FIRST)-2
        raw=[dict(time=v,end=v+1800) for v in m.SLOTS[t-25:t+15]]
        days=[dict(end=v) for v in m.CLOSES if v<DAY][-25:]+[dict(end=DAY+3600)]
        with (patch.object(m,"bars",side_effect=lambda d,tf:raw if tf=="30m" else days),
              patch.object(selection,"features",return_value=ITEM) as extract,
              patch.object(learning,"drill",return_value=example())):
            doc=dict(received=DAY+86400)
            cards,end,count=learning.practice(doc,cfg,0,DAY+86400)
            self.assertEqual((len(cards),count,end),(1,1,ITEM["asof"]))
            extract.assert_called_once_with(doc,14,1)
            self.assertEqual(learning.practice(doc,cfg,end,DAY+86400),([],end,0))

    def test_auto_practice_stays_local_and_does_not_change_portfolio(self):
        with (tempfile.TemporaryDirectory() as root,patch.object(autopilot.time,"time",return_value=DAY),
              patch.object(learning,"batch",return_value=([example()],2,[])) as train,
              patch.object(selection,"evaluate",side_effect=AssertionError("no Claude")),
              patch.object(selection,"collect",side_effect=AssertionError("no TWS"))):
            path=Path(root)/"sim.json"
            e=autopilot.Engine(path)
            before=deepcopy(e.data()["book"])
            e.practice(lambda:["XYZ"])
            reloaded=autopilot.Engine(path)
            reloaded.practice(list)
            train.assert_called_once()
            self.assertEqual(reloaded.data()["book"],before)
            self.assertEqual(reloaded.state()["learning"]["drills"],1)
            self.assertEqual(reloaded.state()["count"],0)
            self.assertFalse(reloaded.state()["enabled"])
            reloaded.settings(robot.Settings(learning="off"))
            with self.assertRaises(m.Problem):
                reloaded.practice(list,force=True)

    def test_models_and_legacy_upgrade(self):
        cfg=robot.Settings.saved({"noteModel":"claude-sonnet-4-6","interval":30})
        self.assertEqual(cfg.decision_model(),"claude-haiku-5-5")
        self.assertEqual(cfg.decision_model(True),"claude-sonnet-5-6")
        self.assertEqual(cfg.reviewModel,"claude-opus-5-6")
        self.assertEqual(robot.Settings().decision_model(),"claude-sonnet-5-6")
        for field in ("model","scanModel","reviewModel"):
            with self.assertRaises(ValidationError):
                robot.Settings(**{field:"made-up"})

    def test_anonymous_recall_only_in_simulation_and_live_requires_review(self):
        a={**ITEM,"cases":[["历史练习",.9,1.4,"tp",56,.8]]}
        with (patch.object(research,"key",return_value="fake"),patch.object(selection.httpx,"Client") as client):
            post=client.return_value.__enter__.return_value.post
            post.return_value.status_code=200
            post.return_value.json.return_value={"stop_reason":"end_turn","content":[dict(type="text",text=json.dumps(dict(summary="ok",picks=[])))]}
            selection.evaluate([a],"claude-haiku-5-5",False)
            req=post.call_args.kwargs["json"]
            self.assertEqual(req["model"],"claude-haiku-5-5")
            self.assertIn("历史模拟案例",req["messages"][0]["content"])
            self.assertNotIn("XYZ",str(req))
            with self.assertRaises(m.Problem):
                selection.evaluate([a],"claude-sonnet-5-6",False,live=True,focus=[1])
            self.assertNotIn("历史练习",str(post.call_args.kwargs["json"]))

    def test_review_read_only_cached_and_anonymous(self):
        with (tempfile.TemporaryDirectory() as root,patch.object(research,"key",return_value="fake"),
              patch.object(strategy_review.httpx,"Client") as client):
            post=client.return_value.__enter__.return_value.post
            post.return_value.status_code=200
            report=dict(evidence="少",weakness="偏差",experiment="对照")
            post.return_value.json.return_value={"stop_reason":"end_turn","usage":dict(input_tokens=41,output_tokens=44),
                "content":[dict(type="text",text=json.dumps(report))]}
            e=autopilot.Engine(Path(root)/"sim.json")
            learning.store(e.data(),example())
            before=deepcopy(e.data())
            e.retrospective()
            e.retrospective()
            post.assert_called_once()
            payload=post.call_args.kwargs["json"]
            self.assertEqual(payload["model"],"claude-opus-5-6")
            self.assertNotIn("XYZ",str(payload))
            self.assertNotIn("tools",payload)
            self.assertEqual(e.data()["book"],before["book"])
            self.assertEqual(e.data()["settings"],before["settings"])
            self.assertFalse(e.state()["enabled"])
            self.assertEqual(e.state()["learning"]["review"]["evidence"],"少")
            self.assertEqual(e.state()["count"],0)
