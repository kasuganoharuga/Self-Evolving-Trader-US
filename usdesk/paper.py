"""USD cash ledger, integer cents. No dependency on a broker client."""
from decimal import Decimal, ROUND_HALF_UP
import json
import time

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from .market import LOCAL, Problem, next_slot, last_due, save, series, symbol

FILE = LOCAL / "paper.ledger"
START = 10_000_000


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    symbol: str = Field(max_length=10)
    side: Literal["buy","sell"]
    qty: int = Field(strict=True, ge=1, le=100000)
    limit: float | None = Field(None,gt=0,le=10000000)
    stop: float | None = Field(None,gt=0,le=10000000)
    target: float | None = Field(None,gt=0,le=10000000)


def cents(x):
    if x is None:
        return None
    return int((Decimal(str(x))*100).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def blank():
    return dict(cash=START, positions={}, orders=[], trades=[], realized=0, seq=0)


def book():
    return json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else blank()


def commit(b):
    if b["cash"] < 0 or any(p["qty"] <= 0 for p in b["positions"].values()):
        raise Problem("模拟账户校验失败。")
    if b["cash"] + sum(p["cost"] for p in b["positions"].values()) != START+b["realized"]:
        raise Problem("模拟账本不平，未写入。")
    save(FILE,b)


def place(b, req, price, start):
    sym = symbol(req.symbol)
    if any(o["symbol"]==sym for o in b["orders"]):
        raise Problem("该股票已有挂单或保护单，请先撤销。")
    limit, stop, target = [cents(x) for x in (req.limit,req.stop,req.target)]
    if any(x is not None and (y<1 or Decimal(str(x)) * 100 != y)
           for x,y in zip((req.limit,req.stop,req.target),(limit,stop,target))):
        raise Problem("请填写精确到美分的正数价格。")
    ref = limit or cents(price)
    if req.side == "sell":
        if stop or target:
            raise Problem("卖出时无需填写止盈止损。")
        if req.qty > b["positions"].get(sym,{}).get("qty",0):
            raise Problem("模拟持股不足，未开放做空。")
    else:
        if (stop and stop >= ref) or (target and target <= ref):
            raise Problem("止损须低于参考买价，止盈须高于参考买价。")
        reserved = sum(o["reserved"] for o in b["orders"])
        if req.qty * ref > b["cash"]-reserved:
            raise Problem("模拟可用现金不足。")
    b["seq"] += 1
    order = dict(id=b["seq"], symbol=sym,side=req.side,qty=req.qty,limit=limit,stop=stop,
                 target=target, after=start, reserved=req.qty*ref if req.side=="buy" else 0)
    b["orders"].append(order)
    return order


def cancel(b, oid):
    for order in b["orders"]:
        if order["id"] == oid:
            b["orders"].remove(order)
            return
    raise Problem("此模拟挂单已失效。")


def trade(b,o,px,r,reason):
    sym,q = o["symbol"],o["qty"]
    pos = b["positions"].get(sym,dict(qty=0,cost=0))
    pnl = 0
    if o["side"]=="buy":
        free = b["cash"]-sum(k["reserved"] for k in b["orders"] if k["id"]!=o["id"])
        if px*q>free or (o["stop"] and px <= o["stop"]) or (o["target"] and px >= o["target"]):
            b["trades"].append(dict(symbol=sym,time=r["time"],side="reject",reason="现金不足或跳空越过保护价",qty=q,price=px,pnl=0,oid=o["id"]))
            return False
        b["cash"] -= px*q
        b["positions"][sym] = dict(qty=pos["qty"]+q,cost=pos["cost"]+px*q)
    else:
        if q > pos["qty"]:
            raise Problem("持仓数量异常。")
        cost = (pos["cost"]*q+pos["qty"]//2)//pos["qty"]
        b["cash"] += px*q
        pos["qty"] -= q
        pos["cost"] -= cost
        if not pos["qty"]:
            del b["positions"][sym]
        pnl = px*q-cost
        b["realized"] += pnl
    # A protection ticket is a sell when it actually executes.
    side="sell" if o["side"]=="protect" else o["side"]
    b["trades"].append(dict(symbol=sym,time=r["time"],side=side,reason=reason,qty=q,price=px,pnl=pnl,oid=o["id"]))
    return True


def step(b,o,row):
    op, high, low = [cents(row[k]) for k in ("open","high","low")]
    if op < 1 or low < 1:
        raise Problem("价位低于最小模拟精度。")
    limit,sl,tp = o["limit"],o["stop"],o["target"]
    o["after"] = next_slot(row["end"])
    at_open = True
    if o["side"] != "protect":
        is_buy = o["side"] == "buy"
        if limit and ((is_buy and low>limit) or (not is_buy and high<limit)):
            return
        px = (min if is_buy else max)(op,limit) if limit else op
        at_open = px == op
        filled = trade(b,o,px,row,"限价" if limit else "市价")
        if not filled or not is_buy or not (sl or tp):
            cancel(b,o["id"])
            return
        o.update(side="protect",reserved=0,limit=None)
    # Adverse-first when both barriers are touched. A high before intrabar entry
    # cannot be used for a favorable same-bar exit. Known opening gap comes first.
    if at_open and tp and op>=tp:
        px,why = op,"跳空止盈"
    elif sl and low<=sl:
        px,why = min(op,sl),"止损"
    elif at_open and tp and high>=tp:
        px,why = tp,"止盈"
    else:
        return
    trade(b,o,px,row,why)
    cancel(b,o["id"])


def match(b, sym, rows):
    o = next((o for o in b["orders"] if o["symbol"]==sym),None)
    if not o:
        return
    for r in rows:
        if r["time"] < o["after"]:
            continue
        if r["time"] != o["after"]:
            o["issue"] = "缺少连续的 30 分钟行情，已暂停撮合"
            return
        o.pop("issue",None)
        step(b,o,r)
        if o not in b["orders"]:
            break


def submit(doc, req, now):
    rows = series(doc,"30m")
    if rows[-1]["time"] < last_due(now):
        raise Problem("30 分钟行情已过期，请连接 IBKR 更新，或使用历史回放。")
    b = book()
    place(b,req,rows[-1]["close"],next_slot(now))["created"]=int(now)
    commit(b)


def portfolio(prices):
    b = book()
    total = b["cash"]
    for s,pos in b["positions"].items():
        if s not in prices:
            raise Problem("缺少持仓品种的本地行情。")
        val = cents(prices[s])*pos["qty"]
        total += val
        pos.update(mark=prices[s],pnl=val-pos["cost"],value=val)
    b.update(equity=total,initial=START,available=b["cash"]-sum(o["reserved"] for o in b["orders"]))
    b["trades"] = b["trades"][-80:][::-1]
    return b


def replay(doc, tf, count, qty, stop_atr, reward):
    """Fixed historical experiment. No writes. Signal at prior close, fill next open."""
    from .market import analyze
    ctx = analyze(doc, tf, count)
    rows = series(doc,tf)[-count:]
    c = ctx["price"]
    stop = round(c-ctx["atr"]*stop_atr,2)
    target = round(c+ctx["atr"]*stop_atr*reward,2)
    if stop<=0 or target<=c:
        raise Problem("该回放区间无法设置保护价。")
    b = blank()
    req = Ticket(symbol=doc["symbol"],side="buy",qty=qty,stop=stop,target=target)
    o = place(b,req,c,rows[0]["time"])
    for r in rows:
        step(b,o,r)
        if not b["orders"]:
            break
    if b["positions"]:
        trade(b,o,cents(rows[-1]["close"]),rows[-1],"回放期末平仓")
    return dict(start=ctx["asof"], stop=stop,target=target,price=c,trades=b["trades"],
                pnl=b["realized"],bias=ctx["bias"],count=count)
