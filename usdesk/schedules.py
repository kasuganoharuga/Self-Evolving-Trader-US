"""Local review queue for broker-held time windows. No brokerage I/O here."""
from bisect import bisect_right
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo
import re
import secrets
import sqlite3
import time

from pydantic import Field
from . import market as m, tickets, live_limits
from .ibkr import VENUES
from .market import Problem

AU = ZoneInfo("Australia/Melbourne")
DB = m.LOCAL / "scheduled.sqlite3"
TTL = 600
LEAD = 120
CODES = {"PreSubmitted","Submitted","Filled","Cancelled","ApiCancelled","Inactive","Unknown"}


class Request(tickets.Draft):
    mode: Literal["DRY","PAPER","LIVE"]
    start: int = Field(gt=0,lt=4102444800)
    end: int = Field(gt=0,lt=4102444800)
    conid: int = Field(gt=0)


class Plan(Request):
    ref: str = Field(pattern=r"^S[A-F0-9]{10}$")
    venue: str = Field(pattern=r"^[A-Z ]{1,24}$")
    created: int
    immediate: bool=False
    automatic: bool=False
    stop: int | None=Field(default=None,gt=0)
    target: int | None=Field(default=None,gt=0)

    @property
    def expires(self):
        if self.immediate:
            return min(self.created+(90 if self.automatic else 300),self.end-30)
        return min(self.created + TTL, self.start - LEAD)

    def check(self,now):
        if self.stop is not None or self.target is not None:
            if (self.mode!="LIVE" or self.action!="BUY" or not self.stop or not self.target or
                    not self.stop<self.value*100/self.qty<self.target):
                raise Problem("保护价格或方向有误。")
        if self.automatic and (not self.stop or self.action!="BUY" or not self.immediate):
            raise Problem("AI 建仓必须附带双向保护，退出只允许修改原保护单。")
        if self.mode=="DRY" or self.venue not in VENUES:
            raise Problem("演练或上市地无效，无法送交券商。")
        if not self.created<=now<self.expires:
            raise Problem("预约复核已过期或本机时间异常，未发送。请重新确认时段。")
        if self.immediate:
            session=m.clock(now)
            if self.start!=self.created or self.mode!="LIVE" or not session["open"] or session["next"]!=self.end:
                raise Problem("即时委托只在本日美股常规时段有效。")
        else:
            validate_window(self,now)


def sessions(now):
    """Five upcoming US sessions. Epoch seconds avoid ambiguous local timestamps."""
    first=bisect_right(m.CLOSES,now+LEAD+60)
    result=[]
    for op,cl in zip(m.OPENS[first:first+6],m.CLOSES[first:first+6]):
        start=max(op,((int(now)+LEAD)//60+1)*60)
        if start>=cl:
            continue
        default=min(cl-60,max(op,((int(now)+LEAD+TTL)//60+1)*60))
        result.append(dict(open=op,close=cl,earliest=start,default=default,
                           early=cl-op<23400,day=m.et(op).date().isoformat()))
        if len(result)==5:
            break
    return result


def validate_window(req,now):
    if req.start%60 or req.end%60 or req.start<=now+LEAD or req.end<=req.start:
        raise Problem("按整分钟预约，须至少提前两分钟完成复核，结束时间要晚于开始时间。")
    if not any(s["open"]<=req.start<req.end<=s["close"] for s in sessions(now)):
        raise Problem("开始与到期须在未来五个交易时段之一，且属于同一天的美股常规时段。")


def local_time(t,zone):
    return datetime.fromtimestamp(t,zone).strftime("%Y-%m-%d %H:%M %Z")


def wire_time(t):
    # TWS API UTC form. Unlike a space separator, the dash has no local timezone default.
    return datetime.fromtimestamp(t,timezone.utc).strftime("%Y%m%d-%H:%M:%S")


def describe(p):
    return dict(**p.model_dump(),amount=f"{p.value:.2f}", expires=p.expires,
                aus=[local_time(t,AU) for t in (p.start,p.end)],
                ny=[local_time(t,m.NY) for t in (p.start,p.end)],
                gat=wire_time(p.start),gtd=wire_time(p.end))


@contextmanager
def transaction():
    # A durable, exclusive claim must commit before placeOrder is ever called.
    with closing(sqlite3.connect(DB,timeout=4)) as db, db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS plans(
            ref TEXT PRIMARY KEY, body TEXT NOT NULL, mode TEXT NOT NULL, conid INTEGER NOT NULL,
            start INTEGER NOT NULL, end INTEGER NOT NULL, expires INTEGER NOT NULL,
            state TEXT NOT NULL, updated INTEGER NOT NULL, order_id INTEGER, perm_id INTEGER
        )""")
        yield db


def expire(db,now):
    db.execute("UPDATE plans SET state='Expired',updated=? WHERE state='Draft' AND expires<=?",(now,now))


def immediate(req,doc,automatic=False):
    now=int(time.time())
    session=m.clock(now)
    if req.mode!="LIVE" or not session["open"] or session["next"]-now<=30:
        raise Problem("即时限价委托仅支持常规交易时段。休市时请使用预约下单。")
    data=Request(**req.model_dump(),start=now,end=session["next"],conid=doc["conid"])
    return prepare(data,doc,immediate=True,automatic=automatic)


def prepare(req,doc,*,immediate=False,automatic=False):
    now=req.start if immediate else int(time.time())
    if not immediate:
        validate_window(req,now)
    if (doc["symbol"]!=req.symbol or doc["venue"] not in VENUES or doc["conid"]!=req.conid):
        raise Problem("标的合约已变化，请重新选择股票。")
    stop=target=None
    if req.mode=="LIVE" and req.action=="BUY":
        cfg=live_limits.Protection(**live_limits.info()["protection"])
        if automatic or cfg.manual=="attach":
            stop,target=cfg.prices(req.price)
    plan=Plan(**req.model_dump(),ref="S"+secrets.token_hex(5).upper(),stop=stop,target=target,
              venue=doc["venue"],created=now,immediate=immediate,automatic=automatic)
    if req.mode=="DRY":
        return {**describe(plan),"state":"Rehearsal","ref":None,"expires":None}
    plan.check(time.time())
    if req.mode=="LIVE":
        live_limits.check_amount(plan,live_limits.info()["cap"])
    with transaction() as db:
        expire(db,now)
        rows=db.execute("""SELECT body,state FROM plans WHERE mode=? AND conid=? AND start<? AND end>?
                       AND state NOT IN ('Expired','Discarded')""",
                      (req.mode,req.conid,req.end,req.start)).fetchall()
        if any(not (immediate and req.action=="SELL" and row["state"] in ("Filled","Submitted","PreSubmitted")
                   and Plan.model_validate_json(row["body"]).action=="BUY") for row in rows):
            raise Problem("同环境、同合约已有重叠预约。先查看记录并核对 TWS，勿重复提交。")
        db.execute("""INSERT INTO plans(ref,body,mode,conid,start,end,expires,state,updated)
            VALUES(?,?,?,?,?,?,?,'Draft',?)""",
            (plan.ref,plan.model_dump_json(),plan.mode,plan.conid,plan.start,plan.end,plan.expires,now))
    return dict(**describe(plan),state="Draft")


def _pending(db,ref):
    if not re.fullmatch("S[A-F0-9]{10}",ref):
        raise Problem("请输入以 S 开头的预约复核码。")
    row=db.execute("SELECT * FROM plans WHERE ref=? AND state='Draft'",(ref,)).fetchone()
    if not row:
        raise Problem("预约不存在、已作废或已进入发送流程。请核对记录和 TWS。")
    p=Plan.model_validate_json(row["body"])
    if any(getattr(p,key)!=row[key] for key in ("ref","mode","conid","start","end","expires")):
        raise Problem("预约记录不一致，已停止。")
    p.check(time.time())
    return p


def pending(ref):
    with transaction() as db:
        return _pending(db,ref)


def discard(ref):
    with transaction() as db:
        _pending(db,ref)
        db.execute("UPDATE plans SET state='Discarded',updated=? WHERE ref=?",(int(time.time()),ref))
    return {"ok":True}


def claim(p):
    with transaction() as db:
        if _pending(db,p.ref)!=p:
            raise Problem("预约参数已变化，已停止。")
        # The result stays Unknown even if the process dies at an ambiguous point.
        db.execute("UPDATE plans SET state='Unknown',updated=? WHERE ref=?",(int(time.time()),p.ref))


def receipt(p,state,order_id=None,perm_id=None):
    if state not in CODES:
        raise Problem("未知委托回报。请核对 TWS。")
    with transaction() as db:
        db.execute("""UPDATE plans SET state=?,updated=?,order_id=?,perm_id=?
                  WHERE ref=? AND state='Unknown'""",
                  (state,int(time.time()),order_id,perm_id,p.ref))


def recent():
    if not DB.is_file():
        return []
    with transaction() as db:
        expire(db,int(time.time()))
        rows=db.execute("SELECT * FROM plans ORDER BY (state='Draft') DESC, updated DESC, rowid DESC LIMIT 40")
        return [dict(**describe(Plan.model_validate_json(r["body"])),state=r["state"],
                     updated=r["updated"],orderId=r["order_id"],permId=r["perm_id"]) for r in rows]
