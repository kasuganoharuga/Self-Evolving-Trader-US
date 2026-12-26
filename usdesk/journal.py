"""Projection for the local history tab. Never requests broker or model data."""
from contextlib import closing
from datetime import date
import json
import math
import re
import sqlite3

from . import live_limits, market as m, research
from .market import Problem

PAGE_SIZE=12
SECTIONS=("decisions","cards","sim","live","events")


def fields(row,*names):
    return {k:row[k] for k in names if k in row}


def notes(folder):
    seen=set()
    for root in (folder,folder/"note_history"):
        for path in root.glob("note_*.json"):
            parsed=re.fullmatch(r"note_([A-Z.]{1,8})_(30m|1h|4h|1d|1w)(?:_[-a-z0-9_]+)?\.json",path.name)
            if not parsed:
                continue
            symbol,tf=parsed.groups()
            try:
                note=json.loads(path.read_text(encoding="utf-8"))
                if note["model"] not in research.MODELS:
                    continue
                key=(symbol,tf,note["model"],int(note["created"]))
                if key in seen:
                    continue
                seen.add(key)
                yield dict(at=key[-1],symbol=symbol,tf=tf,kind="note",
                           **fields(note,"model","asof","summary","trigger","risk","view","tokens"))
            except (OSError,KeyError,ValueError,TypeError):
                continue


def selection_entry(h,kind):
    return dict(kind=kind,**fields(h,"at","asof","model","manual","summary","symbols","usd","tokens","sources","skipped","recalled"),
                picks=[fields(p,"symbol","reason","action","result","oid","cases") for p in h["picks"]])


def broker():
    events,decisions=[],[]
    if not live_limits.DB.exists():
        return events,decisions
    # Read-only handles. Do not expose any account identifiers, order references or authorization material.
    with closing(sqlite3.connect(live_limits.DB.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        db.row_factory=sqlite3.Row
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "decision_log" in tables:
            for row in db.execute("SELECT body FROM decision_log"):
                decisions.append(selection_entry(json.loads(row["body"]),"live"))
        if "desk_executions" in tables:
            for row in db.execute("""SELECT f.stamp AS at,f.side,f.qty,f.price,f.leg,e.symbol,
                  e.scope='AI' AS ai FROM desk_executions f JOIN exposure e USING(ref)"""):
                events.append(dict(kind="fill",**dict(row)))
        if {"exposure","brackets"}<=tables:
            for row in db.execute("""SELECT e.created AS at,e.side,e.qty,e.symbol,e.scope='AI' AS ai,
                   e.state,b.target,b.stop,b.status,b.updated,b.note FROM exposure e LEFT JOIN brackets b USING(ref)"""):
                events.append(dict(kind="receipt",**dict(row)))
    return events,decisions


def trades(book,kind,history=()):
    reasons={}
    legacy={}
    for h in history:
        for p in h["picks"]:
            if p.get("oid") is not None:
                reasons.setdefault((p["oid"],p["symbol"],p["action"]),p["reason"])
            elif p["action"]=="BUY" and p["result"].startswith("模拟限买"):
                legacy.setdefault(p["symbol"],(h["at"],p["reason"]))
    out=[]
    for o in book["orders"]:
        s=o["symbol"]
        ref=o["id"]
        old=legacy.get(s)
        why=reasons.get((ref,s,"BUY"),"")
        stamp=o.get("created")
        if not stamp and old and m.next_slot(old[0])==o["after"]:
            stamp,why=old
        out.append(dict(kind=kind,category="pending",at=stamp or o["after"],planned=not stamp,why=why,
                        **fields(o,"symbol","side","qty","limit","target","stop","exitAfter","after","reserved","issue")))
    for t in book["trades"]:
        side="sell" if t["side"]=="protect" else t["side"]
        ref=t.get("oid")
        symbol=t["symbol"]
        out.append(dict(kind=kind,category="rejected" if side=="reject" else "trade",at=t["time"],side=side,
                        why=reasons.get((ref,symbol,"BUY"),""),
                        exitWhy=reasons.get((ref,symbol,"EXIT"),"") if t["reason"]=="AI 退出" else "",
                        **fields(t,"symbol","qty","reason","price","pnl")))
    return out


def cases(d):
    for origin in ("cards","archive"):
        for c in d.get(origin,[]):
            yield dict(kind="case",at=c["known"],archived=origin=="archive",
                       **fields(c,"source","symbol","result","outcome","cycle","short","interval","asof","reason"),
                       labels=fields(c.get("labels",{}),"mfe_R","mae_R","mfe_bar","tb_bar","tb_label","hold_to_time_R"))


def select(row,symbol,mode,begin,end):
    if begin or end:
        day=m.et(row["at"]).date()
        if (begin and day<begin) or (end and day>end):
            return False
    if symbol and not (row.get("symbol","").startswith(symbol) or
                       any(s.startswith(symbol) for s in row.get("symbols",[])) or
                       row.get("text","").startswith(symbol)):
        return False
    if mode=="all":
        return True
    if mode in ("BUY","WATCH","EXIT"):
        return any(p["action"]==mode and p["symbol"].startswith(symbol) for p in row.get("picks",[]))
    if mode=="profit":
        return row.get("result",0)>0
    if mode=="loss":
        return row.get("result",0)<0
    if mode=="archived":
        return row.get("archived",False)
    if mode in ("buy","sell"):
        return (row.get("category")=="trade" or row["kind"]=="fill") and row["side"].lower()==mode
    return mode in (row["kind"],row.get("category"),row.get("source"))


def page(d,manual,folder,section="decisions",symbol="",mode="all",start="",end="",number=1):
    symbol=symbol.strip().upper()
    if section not in SECTIONS or not re.fullmatch(r"[A-Z.]{0,8}",symbol) or number<1 or len(mode)>16:
        raise Problem("请检查筛选条件。")
    try:
        begin=date.fromisoformat(start) if start else None
        until=date.fromisoformat(end) if end else None
        if begin and until and begin>until:
            raise ValueError()
    except ValueError:
        raise Problem("起始日期不能晚于结束日期。") from None
    try:
        live,live_picks=broker()
    except (sqlite3.Error,KeyError,ValueError,TypeError):
        raise Problem("本地实盘回报暂时无法读取，请核对本机记录。") from None
    history=d.get("history",[])
    decisions=[selection_entry(h,"selection") for h in history]+live_picks+list(notes(folder))
    reviews=list(d.get("reviewHistory",[]))
    if d.get("review"):
        reviews.append(d["review"])
    decisions.extend(dict(kind="review",**fields(r,"at","evidence","weakness","experiment","model","usd","tokens")) for r in reviews)
    sim=trades(d["book"],"ai",history)+trades(manual,"manual")
    counts=dict(decisions=len(decisions),cards=len(d.get("cards",[]))+len(d.get("archive",[])),
                sim=len(sim),live=len(live),events=len(d["log"]))
    totals=dict(counts,drills=d.get("trials",0),pending=sum(t["category"]=="pending" for t in sim),
                aiBuys=sum(t["side"]=="buy" and t["category"]=="trade" and t["kind"]=="ai" for t in sim),
                liveBuys=sum(t["side"]=="BUY" and t["kind"]=="fill" for t in live),
                liveFills=sum(t["kind"]=="fill" for t in live),scans=len(history))
    data=dict(decisions=decisions,cards=cases(d),sim=sim,live=live,
              events=(dict(kind="event",at=r["at"],text=r["text"]) for r in d["log"]))[section]
    records=[row for row in data if select(row,symbol,mode,begin,until)]
    records.sort(key=lambda row:(row.get("category")=="pending",row["at"]),reverse=True)
    pages=max(1,math.ceil(len(records)/PAGE_SIZE))
    number=min(number,pages)
    return dict(section=section,totals=totals,total=len(records),number=number,pages=pages,
                rows=records[(number-1)*PAGE_SIZE:number*PAGE_SIZE],models={k:v[0] for k,v in research.MODELS.items()})
