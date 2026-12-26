"""Daily, regular-session AI results. All numbers use fills, never order intentions.
No account/position requests. A benchmark failure must not block the strategy.
"""
from collections import defaultdict
from contextlib import closing
from datetime import date
from decimal import Decimal as D
import json
import math
import sqlite3
import time

from . import ibkr, live_limits, market as m

PERIODS={"month":21,"quarter":63,"year":252,"all":None}
ZERO=D(0)


def _num(x,digits=2):
    return None if x is None else float(round(x,digits))


def ledger(sim,account):
    """Return timestamps, ticker, direction, shares and USD price. Keep ledgers separate."""
    if account=="sim":
        fills=[(r["time"],r["symbol"],r["side"],D(r["qty"]),D(r["price"])/100)
               for r in sim["book"]["trades"] if r["side"] in ("buy","sell")]
        return fills,sim.get("capHistory") or [[0,sim["settings"]["cap"]]],dict(sim["contracts"]),False
    if account!="live":
        raise m.Problem("未知的统计账户。")
    if not live_limits.DB.exists():
        return [],[[0,live_limits.DEFAULT]],{},False
    sql=live_limits.DB.resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(sql,uri=True,timeout=2)) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        caps=[[0,live_limits.DEFAULT]]
        if "settings" in tables:
            caps=[[0,db.execute("SELECT cap FROM settings").fetchone()[0]]]
        if "budget_history" in tables:
            caps=db.execute("SELECT stamp,cap FROM budget_history ORDER BY stamp,rowid").fetchall() or caps
        held={}
        fills=[]
        if "exposure" in tables:
            held=dict(db.execute("SELECT symbol,conid FROM exposure WHERE scope='AI'"))
        if "desk_executions" in tables:
            for t,s,side,q,p in db.execute("""SELECT f.stamp,e.symbol,lower(f.side),f.qty,f.price
                FROM desk_executions f JOIN exposure e USING(ref)
                WHERE e.scope='AI' ORDER BY f.stamp,f.rowid"""):
                fills.append((t,s,side,D(q),D(p)))
        return fills,caps,held,bool(held)


def _history(doc):
    # Store only the closing values. Unfinished bars are discarded.
    return {m.et(r["end"]).date().isoformat():r["close"] for r in m.bars(doc,"1d")}


def _archive():
    try:
        obj=json.loads((m.LOCAL/"performance_closes.json").read_text(encoding="utf-8"))
        return obj if isinstance(obj,dict) else {}
    except (OSError,ValueError):
        return {}


def _quotes(s,archive,conid=None):
    key=s+":"+str(conid or 0)
    data=dict(archive.get(key,{}))
    if s!="@SPX":
        for folder in (m.LOCAL/"ai_quotes",m.LOCAL):
            try:
                doc=json.loads((folder/(m.symbol(s)+".json")).read_text(encoding="utf-8"))
                if doc["symbol"]==s and (not conid or doc["conid"]==conid):
                    data.update(_history(doc))
            except (OSError,KeyError,TypeError,ValueError,m.Problem):
                continue
    return {day:D(str(x)) for day,x in data.items() if isinstance(x,(int,float)) and x>0 and math.isfinite(x)}


def completed(now):
    return [d.isoformat() for d,(_,end) in m.DAYS.items() if end+m.BUFFER<=now]


def update_cache(sim,stop,attempted):
    """Independent best-effort market data task. Only the existing read-only feed is used."""
    day=completed(time.time())[-1]
    wanted={("@SPX",None),("SPY",None)}
    for kind in ("sim","live"):
        fills,_,contracts,_=ledger(sim,kind)
        for t,s,side,q,px in fills:
            wanted.add((s,contracts.get(s)))
    cache=_archive()
    for s,cid in sorted(wanted,key=lambda v:(v[0],v[1] or 0)):
        if stop.is_set() or not ibkr.login.connected():
            break
        key=s+":"+str(cid or 0)
        if day in cache.get(key,{}) or attempted.get(key,0)>time.monotonic():
            continue
        # Backfill held positions from available daily bars before requesting anything.
        known=_quotes(s,cache,cid)
        if known:
            cache[key]={d:float(p) for d,p in known.items()}
        if day not in known:
            try:
                generation=ibkr.login.generation
                received=int(time.time())
                with ibkr.connect() as reader:
                    bars=reader.daily_closes(s,cid)
                if generation!=ibkr.login.generation:
                    return
                fresh=_history(dict(received=received,bars={"1d":bars}))
                cache.setdefault(key,{}).update(fresh)
            except Exception:
                attempted[key]=time.monotonic()+(3600 if s=="@SPX" else 600)
        if cache.get(key):
            m.save(m.LOCAL/"performance_closes.json",cache)
        if stop.wait(1):
            break


def worker(engine,stop):
    attempted={}
    while not stop.wait(45):
        if not ibkr.login.connected():
            continue
        try:
            with engine.lock:
                snap=engine.data()
            update_cache(snap,stop,attempted)
        except Exception:
            pass  # Optional cache work never changes order processing or the private ledger.
        if stop.wait(240):
            break


def _summary(results):
    n=len(results)
    wins=sum(p>0 for p,r in results)
    return dict(n=n,wins=wins,winRate=_num(D(100)*wins/n) if n else None,
                mean=_num(sum(r for p,r in results)/n,4) if n else None,
                profit=_num(sum((p for p,r in results),ZERO)))


def calculate(fills,caps,days,prices,benchmarks,period):
    """Cash flow neutral, linked end-of-day returns. One completed position is one trial."""
    if period not in PERIODS:
        raise m.Problem("未知的统计区间。")
    span=PERIODS[period]
    grouped=defaultdict(list)
    for t,s,side,q,p in sorted(fills,key=lambda row:row[0]):
        grouped[m.et(t).date().isoformat()].append((s,side,q,p))
    start=min(grouped,default=None)
    pending=sum(len(v) for d,v in grouped.items() if d>days[-1])
    sessions=days[days.index(start):] if start in days else []
    valid_days=set(days)
    if any(d<=days[-1] and d not in valid_days for d in grouped):
        raise m.Problem("成交日期与交易日历不匹配，暂停统计。")
    pos={}
    realized=previous=ZERO
    results=[]
    rows=[]
    error=None
    budget=D(caps[0][1])
    changes=iter(caps)
    change=next(changes,None)
    for day in sessions:
        end=m.DAYS[date.fromisoformat(day)][1]
        while change and change[0]<=end:
            budget=D(change[1])
            change=next(changes,None)
        daily=[]
        for sym,side,q,price in grouped[day]:
            # Average cost for realized P/L. Aggregate partial executions until flat.
            lot=pos.setdefault(sym,[ZERO,ZERO,ZERO,ZERO])
            if not q.is_finite() or not price.is_finite() or q<=0 or price<=0:
                raise m.Problem("成交价格或数量异常，暂停统计。")
            if side=="buy":
                lot[0]+=q
                lot[1]+=q*price
                lot[2]+=q*price
            elif side=="sell" and lot[0]>=q:
                basis=lot[1] if q==lot[0] else lot[1]*q/lot[0]
                gain=q*price-basis
                lot[0]-=q
                lot[1]-=basis
                lot[3]+=gain
                realized+=gain
                if not lot[0]:
                    daily.append((lot[3],lot[3]*100/lot[2]))
                    del pos[sym]
            else:
                raise m.Problem("成交记录不完整，无法匹配买卖。请核对成交记录。")
        missing=sorted(s for s in pos if day not in prices.get(s,{}))
        if missing or budget+previous<=0:
            error=dict(day=day,symbols=missing)
            break
        unrealized=sum((v[0]*prices[s][day]-v[1] for s,v in pos.items()),ZERO)
        profit=realized+unrealized
        diff=profit-previous
        rate=diff/(budget+previous)
        rows.append(dict(day=day,pnl=_num(diff),daily=_num(rate*100,5),equity=_num(budget+profit),
                         rate=rate,delta=diff,realized=_num(realized),openPnl=_num(unrealized),
                         closed=len(daily),wins=sum(p>0 for p,r in daily),cap=int(budget)))
        previous=profit
        results.extend(daily)
    # Ranges are based on exchange sessions, never on fill count or calendar days.
    cutoff=days[-min(len(days),span)] if span else days[0]
    selected=[r for r in rows if r["day"]>=cutoff]
    if selected:
        first=days.index(selected[0]["day"])
        axis=([days[first-1]] if first>0 else [])+[r["day"] for r in selected]
    else:
        axis=days[-(min(span or 21,252)+1):]
    benchmark=None
    quote={}
    for name in ("SPX","SPY"):
        data=benchmarks.get(name,{})
        if len(axis)>1 and all(data.get(d,ZERO)>0 for d in axis):
            benchmark=name
            quote=data
            break
    def index_r(d):
        return (quote[d]/quote[axis[0]]-1)*100 if benchmark else None
    curve=[dict(day=d,benchmark=_num(index_r(d),5),strategy=None) for d in axis]
    nav=peak=D(1)
    max_dd=total=ZERO
    closed=wins=0
    if selected and curve[0]["day"]<selected[0]["day"]:
        curve[0]["strategy"]=0
    for i,row in enumerate(selected):
        nav*=1+row.pop("rate")
        total+=row.pop("delta")
        closed+=row["closed"]
        wins+=row["wins"]
        peak=max(peak,nav)
        dd=(peak-nav)*100/peak
        max_dd=max(max_dd,dd)
        step=curve[i+len(curve)-len(selected)]
        step["strategy"]=_num((nav-1)*100,5)
        row.update(drawdown=_num(dd,4),cumulative=step["strategy"],
                   market=_num((quote[row["day"]]/quote[curve[i]["day"]]-1)*100,5) if benchmark else None)
    compare=index_r(axis[-1])
    total_return=(nav-1)*100
    return dict(asof=days[-1],fromDay=axis[0],toDay=axis[-1],benchmark=benchmark,market=_num(compare,4),
                profit=_num(total) if selected else None,rate=_num(total_return,4) if selected else None,
                excess=_num(total_return-compare,4) if selected and benchmark else None,
                drawdown=_num(max_dd,4) if selected else None,closed=closed,wins=wins,
                winRate=_num(D(wins)*100/closed) if closed else None,rows=selected[::-1],curve=curve,
                recent=_summary(results[-20:]),prior=_summary(results[-40:-20]),samples=len(results),
                pending=pending,missing=error,first=start)


def page(sim,account="sim",period="all",now=None):
    try:
        fills,caps,contracts,has_orders=ledger(sim,account)
        archive=_archive()
        px={s:_quotes(s,archive,contracts.get(s)) for s in {f[1] for f in fills}}
        series=dict(SPX=_quotes("@SPX",archive),SPY=_quotes("SPY",archive))
        days=completed(time.time() if now is None else now)
        result=calculate(fills,caps,days,px,series,period)
        return dict(account=account,period=period,cap=caps[-1][1],hasOrders=has_orders,**result)
    except (sqlite3.Error,ArithmeticError,KeyError,TypeError,ValueError,IndexError):
        raise m.Problem("统计数据不完整，请检查本机记录。") from None
