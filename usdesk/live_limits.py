"""Separate, fail-closed real-money policy. No broker connection, no network unlock."""
from contextlib import contextmanager,closing
from decimal import Decimal,ROUND_CEILING,ROUND_HALF_UP
from typing import Literal
import secrets
import sqlite3
import time
from pydantic import BaseModel, ConfigDict, Field
from . import market as m
from .market import Problem

DB=m.LOCAL/"live_limits.sqlite3"
DEFAULT=1000


class Protection(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid",allow_inf_nan=False)
    stopPct: float = Field(default=2,ge=.1,le=25)
    targetPct: float = Field(default=4,ge=.1,le=100)
    overnight: Literal["review","protect"]="review"
    sessions: int = Field(default=1,ge=1,le=5)
    manual: Literal["attach","plain"]="plain"

    def prices(self,entry):
        px=Decimal(str(entry))
        loss=Decimal(str(self.stopPct))
        gain=Decimal(str(self.targetPct))
        stop=int((px*(100-loss)).to_integral_value(rounding=ROUND_HALF_UP))
        target=int((px*(100+gain)).to_integral_value(rounding=ROUND_HALF_UP))
        if not 0<stop<px*100<target:
            raise Problem("保护价无法精确到美分，请调整限价或保护比例。")
        return stop,target


class Budget(BaseModel):
    model_config=ConfigDict(strict=True,extra="forbid")
    cap:int=Field(ge=1,le=10000000)
    protection: Protection | None=None
    revision: int | None=Field(default=None,ge=0)


@contextmanager
def transaction():
    with closing(sqlite3.connect(DB,timeout=4)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1),
                    cap INTEGER NOT NULL, scope TEXT, secret TEXT, deadline INTEGER, revision INTEGER NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO settings(id,cap,revision) VALUES(1,?,0)",(DEFAULT,))
        db.execute("CREATE TABLE IF NOT EXISTS protection(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO protection VALUES(1,?)",(Protection().model_dump_json(),))
        db.execute("""CREATE TABLE IF NOT EXISTS exposure(
            ref TEXT PRIMARY KEY, day TEXT, scope TEXT, conid INTEGER, symbol TEXT, side TEXT,
            qty INTEGER, amount INTEGER, state TEXT, created INTEGER, expiry INTEGER, perm INTEGER)""")
        db.execute("""CREATE TABLE IF NOT EXISTS brackets(
            ref TEXT PRIMARY KEY, owner TEXT NOT NULL, parent INTEGER NOT NULL,
            tp INTEGER NOT NULL, sl INTEGER NOT NULL, tp_perm INTEGER NOT NULL, sl_perm INTEGER NOT NULL,
            target INTEGER NOT NULL, stop INTEGER NOT NULL, filled INTEGER NOT NULL, basis TEXT,
            status TEXT NOT NULL, updated INTEGER NOT NULL, note TEXT NOT NULL DEFAULT '')""")
        db.execute("UPDATE settings SET secret=NULL,scope=NULL,deadline=NULL WHERE deadline<=?",(time.time(),))
        yield db


def parameters(db):
    return Protection.model_validate_json(db.execute("SELECT body FROM protection WHERE id=1").fetchone()[0])


def info():
    with transaction() as db:
        r=db.execute("SELECT * FROM settings").fetchone()
        return dict(cap=r["cap"],active=bool(r["secret"]),until=r["deadline"],protection=parameters(db).model_dump(),
                    role="AI" if r["scope"]=="AI" else "单笔" if r["secret"] else "锁定",
                    revision=r["revision"],unknown=db.execute(
                        "SELECT count(*) FROM exposure WHERE state='Unknown'").fetchone()[0]+db.execute(
                        "SELECT count(*) FROM brackets WHERE status='Changing'").fetchone()[0],
                    brackets=[dict(row) for row in db.execute("""SELECT e.symbol,e.qty,e.day,e.scope='AI' AS ai,
                        b.stop,b.target,b.updated,b.status,b.note FROM brackets b JOIN exposure e USING(ref)
                        ORDER BY b.updated DESC LIMIT 20""")])


def configure(req):
    with transaction() as db:
        secret,revision=db.execute("SELECT secret,revision FROM settings").fetchone()
        if secret:
            raise Problem("请先锁定实盘再调整额度。")
        if req.revision is not None and revision!=req.revision:
            raise Problem("实盘设置已变更，请刷新页面后再保存。")
        if req.protection is not None:
            db.execute("UPDATE protection SET body=? WHERE id=1",(req.protection.model_dump_json(),))
        previous=db.execute("SELECT cap FROM settings").fetchone()[0]
        if previous!=req.cap:
            db.execute("CREATE TABLE IF NOT EXISTS budget_history(stamp INTEGER,cap INTEGER)")
            if not db.execute("SELECT 1 FROM budget_history LIMIT 1").fetchone():
                db.execute("INSERT INTO budget_history VALUES(0,?)",(previous,))
            db.execute("INSERT INTO budget_history VALUES(?,?)",(int(time.time()),req.cap))
        db.execute("UPDATE settings SET cap=?,revision=revision+1",(req.cap,))


def lock():
    with transaction() as db:
        db.execute("UPDATE settings SET scope=NULL,secret=NULL,deadline=NULL,revision=revision+1")


def verify(db,secret,scope):
    row=db.execute("SELECT * FROM settings").fetchone()
    if not secret or row["secret"]!=secret or row["scope"]!=scope or time.time()>=row["deadline"]:
        raise Problem("实盘已锁定或本次授权到期。")
    return row["cap"]


def checked(secret,scope):
    with transaction() as db:
        return verify(db,secret,scope)


@contextmanager
def permit(scope,revision,deadline):
    """Only the dedicated interactive process receives the random, short-lived handle."""
    secret=secrets.token_hex(24)
    with transaction() as db:
        cursor=db.execute("""UPDATE settings SET scope=?,secret=?,deadline=?
                          WHERE secret IS NULL AND revision=? AND ?>?""",
                          (scope,secret,int(deadline),revision,int(deadline),time.time()))
        if cursor.rowcount!=1:
            raise Problem("额度或权限已变更、已有会话或授权时间不足。")
    try:
        yield secret
    finally:
        with transaction() as db:
            db.execute("UPDATE settings SET secret=NULL,scope=NULL,deadline=NULL WHERE secret=?",(secret,))


def cents(value):
    return int((value*100).to_integral_value(rounding=ROUND_CEILING))


def cost_basis(positions,account):
    total=Decimal(0)
    for p in positions:
        units=Decimal(str(p.position))
        if p.account!=account or not units.is_finite():
            raise Problem("持仓数据无法核实。")
        if not units or p.contract.secType!="STK" or p.contract.currency!="USD":
            continue
        cost=Decimal(str(p.avgCost))
        if units<0 or not cost.is_finite() or cost<=0:
            raise Problem("存在空仓或无法核对的美元股票成本，停止买入。")
        total+=units*cost
    return cents(total)


def check_amount(p,cap):
    if p.action=="BUY" and p.value+Decimal("5")>cap:
        raise Problem("本笔买入加 5 美元费用预留已超过独立实盘上限。")


def verify_exposure(db,p,secret,scope,account,positions,fee):
    cap=verify(db,secret,scope)
    if p.mode!="LIVE" or scope not in (p.ref,"AI") or not account.startswith("U"):
        raise Problem("本次授权与交易不匹配。")
    if db.execute("SELECT 1 FROM exposure WHERE state='Unknown' AND (conid=? OR ?='BUY')",
                  (p.conid,p.action)).fetchone():
        raise Problem("有实盘委托结果不明，请先到 TWS 核对，禁止重复下单。")
    if db.execute("SELECT 1 FROM brackets WHERE status='Changing'").fetchone():
        raise Problem("实盘保护单修改未确认，请先核对 TWS。")
    day=m.et(p.start).date().isoformat()
    if p.action=="SELL":
        return day,0
    cfg=parameters(db)
    expected=cfg.prices(p.price) if p.automatic or cfg.manual=="attach" else (None,None)
    if (p.stop,p.target)!=expected or (scope=="AI")!=p.automatic:
        raise Problem("实盘保护设置与草稿不符，请重新复核。")
    existing=cost_basis(positions,account)
    amount=cents(p.value+max(Decimal("5"),fee))
    # Keep a conservative same-day buying budget even across a fill, cancel or restart.
    charged=db.execute("""SELECT COALESCE(sum(amount),0) FROM exposure
                   WHERE side='BUY' AND (day=? OR expiry>?)""",(day,time.time())).fetchone()[0]
    if existing+charged+amount>cap*100:
        raise Problem("美元股票持仓成本、已发送买单和本笔含费用预留的金额合计超过实盘上限。")
    return day,amount


def preview(p,secret,scope,account,positions,fee):
    with transaction() as db:
        return verify_exposure(db,p,secret,scope,account,positions,fee)


def reserve(p,secret,scope,account,positions,fee):
    with transaction() as db:
        day,amount=verify_exposure(db,p,secret,scope,account,positions,fee)
        db.execute("""INSERT INTO exposure VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL)""",
            (p.ref,day,scope,p.conid,p.symbol,p.action,p.qty,amount,"Unknown",int(time.time()),p.end))


@contextmanager
def sending(p,secret,scope):
    """Serialize the final permission check and the synchronous send against a stop."""
    with transaction() as db:
        verify(db,secret,scope)
        result=db.execute("""UPDATE exposure SET perm=-1 WHERE ref=? AND scope=?
                          AND state='Unknown' AND perm IS NULL""",(p.ref,scope))
        if result.rowcount!=1:
            raise Problem("本笔没有有效预算预留或已发出。")
        yield


def record(p,status,perm):
    with transaction() as db:
        db.execute("UPDATE exposure SET state=?,perm=? WHERE ref=? AND state='Unknown'",
                   (status,perm,p.ref))


def ai_attempts(day):
    with transaction() as db:
        return [dict(r) for r in db.execute("SELECT * FROM exposure WHERE scope='AI' AND day=?",(day,))]
