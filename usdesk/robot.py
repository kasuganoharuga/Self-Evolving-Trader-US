"""Independent cash-only simulation. No broker client, order tickets, or tools."""
from bisect import bisect_left,bisect_right
import math
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import paper, market as m, research, learning
from .market import Problem


class Settings(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
    cap: int = Field(default=5000,ge=1,le=10000000)
    interval: Literal[30,60,120]=60
    calls: int = Field(default=6,ge=1,le=20)
    pool: int = Field(default=12,ge=4,le=20)
    universe: Literal["mixed","market","watch"]="mixed"
    minPrice: int = Field(default=10,ge=1,le=1000)
    maxPositions: int = Field(default=4,ge=1,le=8)
    singlePct: float = Field(default=25,ge=1,le=100)
    riskPct: float = Field(default=.5,ge=.05,le=5)
    stopATR: float = Field(default=1.5,ge=.5,le=5)
    reward: float = Field(default=2,ge=.5,le=6)
    ttlBars: int = Field(default=2,ge=1,le=13)
    model: str="claude-sonnet-5-6"
    scanModel: str="claude-haiku-5-5"
    reviewModel: str="claude-opus-5-6"
    learning: Literal["on","off"]="on"
    cardsPerSide: int=Field(default=3,ge=1,le=6)
    matchPct: int=Field(default=65,ge=50,le=95)

    @field_validator("model","scanModel","reviewModel")
    @classmethod
    def known(cls,value):
        if value not in research.MODELS:
            raise ValueError("不支持该模型")
        return value

    def decision_model(self,manual=False):
        return self.scanModel if self.interval==30 and not manual else self.model

    @classmethod
    def saved(cls,raw):
        # The old per-symbol setting has been folded into the daily analysis role.
        return cls(**{k:v for k,v in raw.items() if k!="noteModel"})


def new(cfg=None):
    cfg=cfg or Settings()
    b=paper.blank()
    b["cash"]=cfg.cap*100
    return dict(settings=cfg.model_dump(),book=b,enabled=False,marks={},contracts={},log=[],history=[],
                high=0,dd=0,lastCharge=0,lastBar=0,day="",count=0,latest=0,
                tokens=[0,0],usd=0.,notice="尚未扫描",issue="",lastSync=0)


def funds(d):
    b=d["book"]
    cost=sum(p["cost"] for p in b["positions"].values())
    reserved=sum(o["reserved"] for o in b["orders"])
    value=sum(d["marks"].get(s,0)*p["qty"] for s,p in b["positions"].items())
    cap=d["settings"]["cap"]*100
    room=min(b["cash"],cap-cost)-reserved
    return dict(cost=cost,reserved=reserved,used=cost+reserved,available=room,cash=b["cash"],
                equity=b["cash"]+value,pnl=b["cash"]+value-cap,realized=b["realized"])


def check(d):
    b=d["book"]
    f=funds(d)
    cap=d["settings"]["cap"]*100
    if f["available"]<0 or f["used"]>cap or b["cash"]+f["cost"]!=cap+b["realized"]:
        raise Problem("AI 持仓、挂单或账本与资金上限不符，已拒绝。")
    seen=set()
    for o in b["orders"]:
        s=o["symbol"]
        if o["qty"]<=0 or s in seen or o["side"] not in ("buy","protect"):
            raise Problem("AI 模拟挂单异常。")
        if o["side"]=="buy":
            if s in b["positions"] or not o["limit"] or o["reserved"]!=o["qty"]*o["limit"]:
                raise Problem("AI 限价单占款异常。")
        elif o["reserved"] or b["positions"].get(s,{}).get("qty")!=o["qty"]:
            raise Problem("AI 保护单持股异常。")
        if not o["stop"] or not o["target"] or not d["contracts"].get(s):
            raise Problem("AI 模拟订单缺少保护价或合约。")
        seen.add(s)
    if any(p["qty"]<=0 or s not in seen or not d["marks"].get(s) for s,p in b["positions"].items()):
        raise Problem("AI 持仓需要完整保护单和行情。")


def configure(d,cfg):
    delta=cfg.cap-d["settings"]["cap"]
    if delta:
        import time
        d.setdefault("capHistory",[[0,d["settings"]["cap"]]]).append([int(time.time()),cfg.cap])
    d["book"]["cash"]+=delta*100
    d["settings"]=cfg.model_dump()
    check(d)


def event(d,now,text):
    d["log"].insert(0,dict(at=int(now),text=text))


def instruments(d):
    return {o["symbol"]:d["contracts"][o["symbol"]] for o in d["book"]["orders"]}


def pause(d,now):
    d["enabled"]=False
    b=d["book"]
    for o in b["orders"][:]:
        if o["side"]=="buy":
            paper.cancel(b,o["id"])
        else:
            o.pop("exitAfter",None)
    d["notice"]="自动分析已关闭，保留持仓止盈止损"
    event(d,now,"已暂停并撤回未成交的 AI 买单及主动退出信号，保留保护单。")


def settle(d,docs,now):
    """Match only previously queued orders, chronologically, against finished bars."""
    b=d["book"]
    events=[]
    for o in b["orders"]:
        s=o["symbol"]
        doc=docs.get(s)
        if not doc or doc["conid"]!=d["contracts"][s]:
            o["issue"]="缺少新行情或合约变更"
            continue
        rows=m.bars(doc,"30m")
        if rows[-1]["time"]<m.last_due(now):
            o["issue"]="行情过期"
            continue
        o.pop("issue",None)
        if rows[-1]["time"]>=o["after"]:
            learning.recover_context(d,o,doc)
        events.extend((r["time"],o["id"],s,o,r) for r in rows if r["time"]>=o["after"])
    for _,_,s,o,r in sorted(events):
        if o not in b["orders"] or o.get("issue"):
            continue
        if r["time"]!=o["after"]:
            o["issue"]="半小时线断档，已暂停撮合"
            continue
        start=len(b["trades"])
        if o.get("exitAfter") and r["time"]>=o["exitAfter"]:
            paper.trade(b,o,paper.cents(r["open"]),r,"AI 退出")
            paper.cancel(b,o["id"])
        else:
            paper.step(b,o,r)
            if o in b["orders"] and o["side"]=="buy":
                o["remaining"]-=1
                if o["remaining"]==0 or o["after"]>=o["until"]:
                    paper.cancel(b,o["id"])
                    event(d,now,f"{s} 模拟限价单到期，已释放占款。")
        for t in b["trades"][start:]:
            event(d,now,f"{s} · {t['reason']} · {t['qty']} 股 · ${t['price']/100:.2f}")
        learning.record(d,o,b["trades"][start:],r)
        d["marks"][s]=paper.cents(r["close"])
    for s in instruments(d):
        if s in docs and docs[s]["conid"]==d["contracts"][s]:
            d["marks"][s]=paper.cents(m.bars(docs[s],"30m")[-1]["close"])
    pnl=funds(d)["pnl"]
    d["high"]=max(d["high"],pnl)
    d["dd"]=max(d["dd"],d["high"]-pnl)
    check(d)


def signal(d,item,action,now):
    b=d["book"]
    cfg=Settings(**d["settings"])
    s=item["symbol"]
    o=next((o for o in b["orders"] if o["symbol"]==s),None)
    if item["asof"]!=m.last_due(now)+1800:
        return "行情时点变化，已跳过"
    if action=="WATCH":
        return "继续观察"
    if action=="EXIT":
        if not o:
            return "未持有，不做空"
        if o["side"]=="buy":
            paper.cancel(b,o["id"])
            return "撤回未成交买单"
        if o.get("issue"):
            return "行情不连续，保护单待核对"
        o.setdefault("exitAfter",m.next_slot(now))
        return "已安排下根完整半小时线开盘模拟退出"
    if action!="BUY" or o or s in b["positions"]:
        return "已有仓位或挂单，不加仓"
    if len(b["orders"])>=cfg.maxPositions:
        return "达到持股数量上限"
    if any(order.get("issue") for order in b["orders"]):
        return "已有委托行情异常，暂停新开仓"
    px=paper.cents(item["price"])
    gap=max(1,math.ceil(item["atr"]*cfg.stopATR*100))
    if px<cfg.minPrice*100 or px<=gap:
        return "不符合最低价格或止损要求"
    # Cents = cap in whole dollars multiplied by the percentage number.
    room=min(funds(d)["available"],math.floor(cfg.cap*cfg.singlePct))
    qty=min(room//px,math.floor(cfg.cap*cfg.riskPct)//gap,100000)
    if qty<1:
        return "可用额度或风险预算不足一股"
    start=m.next_slot(now)
    request=paper.Ticket(symbol=s,side="buy",qty=qty,limit=px/100,
                         stop=(px-gap)/100,target=(px+math.ceil(gap*cfg.reward))/100)
    new_order=paper.place(b,request,px/100,start)
    new_order.update(created=int(now),remaining=cfg.ttlBars,until=m.DAYS[m.et(start).date()][1])
    if cfg.learning=="on":
        new_order["_context"]=learning.context(item)
    d["marks"][s]=px
    d["contracts"][s]=item["conid"]
    check(d)
    return f"模拟限买 {qty} 股 × ${px/100:.2f}"


def apply(d,items,report,now):
    picks=[]
    buys=0
    for v in report.picks:
        item=items[v.id-1]
        seq=d["book"]["seq"]
        existing=next((o["id"] for o in d["book"]["orders"] if o["symbol"]==item["symbol"]),None)
        result="本轮已提交两笔买单" if v.action=="BUY" and buys>=2 else signal(d,item,v.action,now)
        if d["book"]["seq"]>seq:
            buys+=1
            ctx=d["book"]["orders"][-1].get("_context")
            if ctx:
                ctx["reason"]=v.reason
        oid=d["book"]["seq"] if d["book"]["seq"]>seq else existing if v.action=="EXIT" else None
        picks.append(dict(symbol=item["symbol"],action=v.action,reason=v.reason,result=result,
                          oid=oid,cases=len(item.get("cases",[]))))
        event(d,now,item["symbol"]+" · "+result)
    check(d)
    return picks


def today(now):
    return m.et(now).date().isoformat()


def usage(d,now):
    return d["count"] if d["day"]==today(now) else 0


def window(d,now):
    """Return the next eligible check and whether a new completed bar is due now."""
    cfg=Settings(**d["settings"])
    first=bisect_right(m.CLOSES,now)
    for op,cl in zip(m.OPENS[first:first+3],m.CLOSES[first:first+3]):
        if usage(d,op)>=cfg.calls:
            continue
        for due in range(op+1800+m.BUFFER,cl-1800,cfg.interval*60):
            if due-m.BUFFER-1800<=d["lastBar"] or now>=due+1800-m.BUFFER:
                continue
            return due,due<=now
    return None,False


def snapshot(d,now):
    b=d["book"]
    exits=[t for t in b["trades"] if t["side"]=="sell"]
    positions=[dict(symbol=s,**p,mark=d["marks"][s],pnl=d["marks"][s]*p["qty"]-p["cost"])
               for s,p in b["positions"].items()]
    return dict(settings=d["settings"],enabled=d["enabled"],models=research.MODELS,**funds(d),
                positions=positions,orders=[{k:v for k,v in o.items() if not k.startswith("_")} for o in b["orders"]],
                trades=b["trades"][-80:][::-1],learning=learning.summary(d),
                closed=len(exits),wins=sum(t["pnl"]>0 for t in exits),drawdown=d["dd"],
                history=d["history"][:20],log=d["log"][:30],count=usage(d,now),next=window(d,now)[0],
                tokens=d["tokens"],usd=d["usd"],notice=d["notice"],issue=d["issue"],lastSync=d["lastSync"],
                billed=d["lastBar"]>=m.last_due(now),keyReady=bool(research.key()))
