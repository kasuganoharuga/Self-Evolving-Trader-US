"""Serial background worker for the local AI experiment. No live execution route."""
from copy import deepcopy
import json
import threading
import time

from . import ibkr, market as m, research, robot, selection, learning, strategy_review
from .market import Problem


class Engine:
    def __init__(self,path=None):
        self.path=path or m.LOCAL/"ai_simulation.json"
        self.lock=threading.RLock()
        self.epoch=0
        self.busy=False
        self.once=False
        self.progress=""
        self.retry=0
        self.studying=False
        self.next_practice=0
        self.reviewing=False
        self.d=None

    def data(self):
        if self.d is None:
            item=json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else robot.new()
            item["settings"]=robot.Settings.saved(item["settings"]).model_dump()
            for t in item["book"]["trades"]:
                if t["side"]=="protect":
                    t["side"]="sell"
            robot.check(item)
            self.d=item
        return self.d

    def save(self,d):
        robot.check(d)
        m.save(self.path,d)
        self.d=d

    def note_model(self):
        with self.lock:
            return self.data()["settings"]["model"]

    def state(self):
        with self.lock:
            return dict(**deepcopy(robot.snapshot(self.data(),time.time())),running=self.busy or self.once,
                        progress=self.progress,connected=ibkr.login.connected(),
                        studying=self.studying,reviewing=self.reviewing)

    def settings(self,cfg):
        with self.lock:
            if self.busy or self.once or self.studying or self.reviewing:
                raise Problem("请等本轮完成或先暂停。")
            d=deepcopy(self.data())
            robot.configure(d,cfg)
            if d["enabled"]:
                d["enabled"]=False
                d["notice"]="设置已更新，定时分析需重新开启"
            robot.event(d,time.time(),"已保存设置。新参数仅用于后续决策。")
            self.save(d)

    def control(self,action):
        with self.lock:
            d=deepcopy(self.data())
            now=time.time()
            if action=="pause":
                self.epoch+=1
                self.once=False
                robot.pause(d,now)
            elif action in ("enable","once"):
                if self.busy or self.once or self.studying or self.reviewing:
                    raise Problem("正在处理另一轮任务，请稍后重试。")
                if not research.key():
                    raise Problem("Claude 密钥不可用。")
                if action=="enable":
                    d.update(enabled=True,notice="定时分析已启用，等待合适的收盘数据。")
                    robot.event(d,now,d["notice"])
                else:
                    self.can_bill(d,now)
                    if not ibkr.login.connected():
                        raise Problem("请先连接 TWS 只读行情。")
                    self.once=True
                    self.progress="本轮等待执行"
            else:
                raise Problem("不支持该操作。")
            self.save(d)

    @staticmethod
    def can_bill(d,now):
        if robot.usage(d,now)>=d["settings"]["calls"]:
            raise Problem("已达本日选股调用上限。")
        if m.last_due(now)<=d["lastBar"]:
            raise Problem("这一根已收盘行情已经请求过选股，等待新数据。")

    def poll(self,watched):
        with self.lock:
            if self.busy or self.studying or self.reviewing:
                return
            now=time.time()
            prev=self.data()
            manual=self.once
            if not manual and (now<self.retry or not ibkr.login.connected()):
                return
            scan=manual or (prev["enabled"] and robot.window(prev,now)[1])
            required=robot.instruments(prev)
            if not scan and not (required and m.last_due(now)>prev["latest"]):
                return
            cfg=robot.Settings(**prev["settings"])
            self.busy=True
            self.once=False
            self.progress="正在查找候选" if scan else "正在结算 AI 模拟账本"
            epoch,gen=self.epoch,ibkr.login.generation
        def valid():
            return epoch==self.epoch and gen==ibkr.login.generation and ibkr.login.connected()
        def ensure():
            if not valid():
                raise Problem("已暂停或行情连接已更改，忽略本轮结果。")
        def show(msg):
            self.progress=msg
        try:
            docs,sources,skipped=selection.collect(required,watched(),cfg,scan,valid,show)
            now=time.time()
            with self.lock:
                ensure()
                d=deepcopy(self.data())
                robot.settle(d,docs,now)
                d["lastSync"]=int(now)
                missing=[s for s in required if s not in docs]
                if not missing:
                    d["latest"]=m.last_due(now)
                d["issue"]=""
                self.save(d)
            if missing or any(o.get("issue") for o in d["book"]["orders"]):
                raise Problem("持仓或挂单行情缺失或断档，暂停本轮决策。")
            if not scan:
                return
            items=[]
            for sym,doc in docs.items():
                try:
                    feat=selection.features(doc)
                    if feat["price"]>=cfg.minPrice or sym in required:
                        feat={**feat,"cases":learning.recall(d,feat,cfg)}
                        items.append(feat)
                except (Problem,ValueError,KeyError,ArithmeticError):
                    skipped.append(sym)
            if not items or not set(required).issubset({x["symbol"] for x in items}):
                raise Problem("没有足够的同一时点行情，未调用 Claude。")
            if not research.LOCK.acquire(blocking=False):
                raise Problem("另一项 Claude 研判正在进行，本轮未调用。")
            try:
                with self.lock:
                    ensure()
                    now=time.time()
                    d=deepcopy(self.data())
                    self.can_bill(d,now)
                    bar=m.last_due(now)
                    if any(x["asof"]!=bar+1800 for x in items) or (not manual and not robot.window(d,now)[1]):
                        raise Problem("行情已切换到下一时段，未发起分析。")
                    # Crash, timeout or restart cannot spend another call on the same bar.
                    d.update(count=robot.usage(d,now)+1,day=robot.today(now),lastBar=bar,lastCharge=int(now),
                             notice="已记录本轮调用。若请求中断，不自动重试。")
                    self.save(d)
                model=cfg.decision_model(manual)
                show(f"{research.MODELS[model][0]} 正在比较 {len(items)} 个品种")
                report,tokens=selection.evaluate(items,model,not m.clock(now)["open"])
            finally:
                research.LOCK.release()
            with self.lock:
                now=time.time()
                d=deepcopy(self.data())
                _,in_fee,out_fee=research.MODELS[model]
                usd=(tokens[0]*in_fee+tokens[1]*out_fee)/1000000
                d.update(tokens=[a+b for a,b in zip(d["tokens"],tokens)],usd=d["usd"]+usd)
                if not valid() or bar!=m.last_due(now) or (not manual and
                        (not m.clock(now)["open"] or m.next_slot(now)>=m.clock(now)["next"])):
                    robot.event(d,now,"行情时段、连接或权限已改变，未采用模型结果。")
                    self.save(d)
                    return
                picks=robot.apply(d,items,report,now)
                rec=dict(at=int(now),asof=bar+1800,model=model,manual=manual,tokens=tokens,usd=usd,
                         picks=picks,summary=report.summary,symbols=[i["symbol"] for i in items],
                         recalled=sum(len(i["cases"]) for i in items),
                         sources=sources,skipped=skipped)
                d["history"].insert(0,rec)
                d.update(notice=f"已分析 {len(items)} 个品种",issue="")
                self.save(d)
        except Exception as exc:
            with self.lock:
                if self.epoch==epoch:
                    d=deepcopy(self.data())
                    d["issue"]=str(exc) if isinstance(exc,Problem) else "本轮异常，未提交新委托。请检查行情和模型设置。"
                    d["notice"]="本轮未完成"
                    robot.event(d,time.time(),d["issue"])
                    self.save(d)
                    self.retry=time.time()+90
        finally:
            with self.lock:
                self.busy=False
                self.progress=""

    def practice(self,watched,force=False):
        with self.lock:
            now=time.time()
            d=self.data()
            cfg=robot.Settings(**d["settings"])
            if self.busy or self.once or self.studying or self.reviewing or cfg.learning!="on":
                if force:
                    raise Problem("请先开启模拟学习并等待当前操作完成。")
                return
            closed=m.clock(now-m.BUFFER)["last"]
            if not force and (now<self.next_practice or d.get("practiceClose",0)>=closed):
                return
            names=[*watched(),*(d["history"][0]["symbols"] if d["history"] else [])]
            self.studying=True
            self.next_practice=now+600
            cursors=dict(d.get("cursors",{}))
            epoch=self.epoch
        def progress(msg):
            self.progress=msg
        try:
            new,trials,skipped=learning.batch(names,cfg,cursors,now,lambda:epoch==self.epoch,progress)
            with self.lock:
                if epoch!=self.epoch:
                    return
                d=deepcopy(self.data())
                for card in new:
                    learning.store(d,card)
                d.update(cursors=cursors,practiceAt=int(now),practiceClose=closed,
                         practiceSkipped=skipped,trials=d.get("trials",0)+trials)
                robot.event(d,now,f"本地练习 {trials} 次，新增 {len(new)} 张历史经验卡，未调用模型。")
                self.save(d)
        finally:
            with self.lock:
                self.studying=False
                self.progress=""

    def retrospective(self):
        with self.lock:
            if self.busy or self.once or self.studying or self.reviewing:
                raise Problem("请等待本轮任务结束。")
            snapshot=deepcopy(self.data())
            if not research.LOCK.acquire(blocking=False):
                raise Problem("请等待其他 Claude 分析完成。")
            self.reviewing=True
        try:
            result,paid=strategy_review.review(snapshot)
            with self.lock:
                if paid:
                    d=deepcopy(self.data())
                    if d.get("review"):
                        d.setdefault("reviewHistory",[]).append(d["review"])
                    d.update(review=result,reviewSpend=d.get("reviewSpend",0)+result["usd"])
                    robot.event(d,time.time(),"策略复盘已保存，不影响下单决策或参数。")
                    self.save(d)
        finally:
            research.LOCK.release()
            with self.lock:
                self.reviewing=False

    def worker(self,stop,watched):
        while not stop.wait(2):
            try:
                self.poll(watched)
                self.practice(watched)
            except Exception:
                # Never replace an unreadable ledger with a fresh one.
                self.progress="AI 账本读写失败，已停止本轮。"
                stop.wait(30)

    def invalidate(self):
        with self.lock:
            self.epoch+=1
            self.once=False


engine=Engine()
