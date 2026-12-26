"""Local evidence from authorized trading sessions. No IB connection or order methods."""
import hashlib
import json
import re
import time
from decimal import Decimal

from . import live_limits as limits


def decision(model,report,items,bar):
    """A proposed action has no implication that it was authorized, sent or filled."""
    picks=[dict(symbol=items[x.id-1]["symbol"],action=x.action,reason=x.reason,
                result="实盘分析信号，成交请查实盘回报") for x in report.picks]
    doc=dict(at=int(time.time()),asof=bar+1800,model=model,summary=report.summary,
             symbols=[x["symbol"] for x in items],picks=picks)
    with limits.transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS decision_log(bar INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO decision_log VALUES(?,?)",(bar,json.dumps(doc,ensure_ascii=False)))


def observe(fills,account):
    """Only consume execution callbacks already received by the authorized process.
    Logging errors must never cause an order to be sent again.
    """
    if not fills or not re.fullmatch("U[0-9]+",account):
        return
    try:
        with limits.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS desk_executions(
                id TEXT PRIMARY KEY, revision INTEGER, ref TEXT, leg TEXT,
                stamp INTEGER, side TEXT, qty TEXT, price TEXT)""")
            for fill in fills:
                try:
                    _save(db,fill,account)
                except (ArithmeticError,TypeError,ValueError,AttributeError,OverflowError):
                    continue
    except Exception:
        print("本次成交回报无法写入本机历史。请在 TWS 核对，不要重复下单。")


def _save(db,fill,account):
    e=fill.execution
    c=fill.contract
    match=re.fullmatch(r"USDesk(S[A-F0-9]{10})([TS]?)",e.orderRef or "")
    if (not match or e.acctNumber!=account or not e.execId or c.secType!="STK" or c.currency!="USD"
            or not e.permId or e.permId<=0):
        return
    ref,leg=match.groups()
    row=db.execute("""SELECT e.symbol,e.conid,e.qty,e.perm,e.side,b.tp_perm,b.sl_perm
        FROM exposure e LEFT JOIN brackets b USING(ref) WHERE e.ref=?""",(ref,)).fetchone()
    if not row or c.conId!=row["conid"] or c.symbol.replace(" ",".")!=row["symbol"]:
        return
    expected=row[{"T":"tp_perm","S":"sl_perm","":"perm"}[leg]]
    side="SELL" if leg else row["side"]
    if expected!=e.permId or e.side!=("BOT" if side=="BUY" else "SLD"):
        return
    qty,price=Decimal(str(e.shares)),Decimal(str(e.price))
    stamp=fill.time
    if (not qty.is_finite() or not price.is_finite() or not 0<qty<=row["qty"] or price<=0
            or stamp.tzinfo is None or not 0<stamp.timestamp()<=time.time()+30):
        return
    # IB publishes corrections with a new final segment of the execution id.
    prefix,sep,suffix=e.execId.rpartition(".")
    correction=bool(sep and prefix and suffix.isdigit() and len(suffix)<=8)
    key=prefix if correction else e.execId
    digest=hashlib.sha256((str(e.permId)+"|"+key).encode()).hexdigest()
    revision=int(suffix) if correction else 0
    db.execute("""INSERT INTO desk_executions VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET revision=excluded.revision, stamp=excluded.stamp,
        qty=excluded.qty,price=excluded.price WHERE excluded.revision>desk_executions.revision""",
        (digest,revision,ref,leg,int(stamp.timestamp()),side,str(qty),str(price)))
