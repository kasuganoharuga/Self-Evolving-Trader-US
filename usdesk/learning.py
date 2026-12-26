"""US-only experience cards. Local historical drills and settled paper trades share retrieval.
No broker, external model, real portfolio, or original cross-market card database is accessed.
"""
from bisect import bisect_right
from collections import Counter
import json
import math

import pandas as pd
from sim import card_features, labels, config
from . import market as m, paper, selection

# Drills sample the first regular half hour. The decision becomes available after
# the normal reporting buffer, so no exercise can enter on the decision candle.
HORIZON=13


def context(item):
    try:
        a,b=item["signal"]
        if len(a)<9 or len(b)<9:
            return None
        cycle={"上行":"极速上涨" if a[3]>=.7 else "上涨通道",
               "下行":"极速下跌" if a[3]<=-.7 else "下跌通道"}.get(a[0],"震荡区间")
        pa=dict(valid=True,htf_available=True,htf_dir=b[0],htf_dist_atr=b[2],
                htf_slope_atr=b[3],ltf_ema_dist_atr_buy=a[2],pos_20_buy=a[4]/100,
                vol_expand_ratio=a[5],**item.get("structure",{}))
        return dict(symbol=item["symbol"],asof=item["asof"],cycle=cycle,interval="30m",
                    features=card_features.features({},pa),short=[a[1],a[2]])
    except (TypeError,KeyError,IndexError,ValueError):
        return None


def label(entry,stop,target,rows):
    """Reuse the original triple-barrier labels on the observed post-fill path only."""
    if len(rows)<2:
        return {}
    episode={"start_index":0,"steps":[
        {"decision":dict(action="place_limit",entry=entry,side="buy",sl=stop,tp1=target,tp2=target)},
        {"decision":{"action":"filled"},"bar_index":0}]}
    return labels.compute_labels(episode,pd.DataFrame(rows))


def example(ctx,src,entry,stop,target,exit_px,why,rows):
    if not ctx or entry<=stop or not rows or rows[0]["time"]<ctx["asof"]:
        return None
    outcome="sl" if "止损" in why else "tp" if "止盈" in why else "exit" if "退出" in why else "time"
    observed=label(entry/100,stop/100,target/100,rows)
    return dict(**ctx,source=src,known=rows[-1]["end"],outcome=outcome,
                result=round((exit_px-entry)/(entry-stop),3),labels=observed)


def store(d,card):
    if not card:
        return
    cards=d.setdefault("cards",[])
    cards.append(card)
    # Keep both sides of each regime. Archive older examples, never delete them.
    group=sorted([x for x in cards if x["cycle"]==card["cycle"] and
                  (x["result"]>0)==(card["result"]>0)],key=lambda x:x["known"])
    if len(group)>=config.COMPRESS_TRIGGER:
        old=group[:-config.COMPRESS_KEEP]
        d.setdefault("archive",[]).extend(old)
        remove={id(x) for x in old}
        d["cards"]=[c for c in cards if id(c) not in remove]


def record(d,o,new_trades,row):
    """Only a completed round trip can teach the simulation. Keep the entry snapshot."""
    if d["settings"]["learning"]!="on" or not o.get("_context"):
        return
    for t in new_trades:
        if t["side"]=="buy":
            o["_entry"]=t["price"]
    if "_entry" not in o:
        return
    path=o.setdefault("_path",[])
    if len(path)<=config.MAX_BARS:
        path.append({k:row[k] for k in ("time","end","high","low","close")})
    for t in new_trades:
        if t["side"]=="sell":
            card=example(o["_context"],"模拟平仓",o["_entry"],o["stop"],o["target"],
                         t["price"],t["reason"],path)
            if card:
                card["known"]=row["end"]
                store(d,card)


def recover_context(d,o,doc):
    """For an older pending buy, only use the original decision time, never newer bars."""
    if o["side"]!="buy" or "_context" in o or d["settings"]["learning"]!="on":
        return
    for h in d.get("history",[]):
        if m.next_slot(h["at"])!=o["after"]:
            continue
        pick=next((p for p in h["picks"] if p["symbol"]==o["symbol"] and p["action"]=="BUY"),None)
        if not pick:
            continue
        try:
            end=h["asof"]
            offsets=[sum(r["end"]>end for r in m.bars(doc,tf)) for tf in ("30m","1d")]
            item=selection.features(doc,*offsets)
            if item["asof"]==end and paper.cents(item["price"])==o["limit"]:
                o["_context"]=dict(context(item),reason=pick["reason"])
        except (m.Problem,KeyError,ValueError,TypeError,ArithmeticError):
            pass
        return


def recall(d,item,cfg):
    query=context(item)
    if not query or cfg.learning!="on":
        return []
    sides=[[],[]]
    for c in d.get("cards",[]):
        if c["interval"]!="30m" or c["cycle"]!=query["cycle"] or c["known"]>=query["asof"]:
            continue
        score=card_features.similarity(query["features"],c["features"])
        if score*100<cfg.matchPct:
            continue
        days=(query["asof"]-c["known"])/86400
        rank=score*2**(-days/config.CARD_RECENCY_HALF_LIFE_DAYS)
        sides[int(c["result"]>0)].append((rank,score,c))
    chosen=[]
    for rows in sides:
        for _,score,c in sorted(rows,key=lambda r:r[0],reverse=True)[:cfg.cardsPerSide]:
            chosen.append([c["source"],round(score,2),c["result"],c["outcome"],*c["short"]])
    return chosen


def drill(item,rows,cfg):
    ctx=context(item)
    if not ctx or len(rows)!=HORIZON:
        return None
    px=paper.cents(item["price"])
    gap=math.ceil(item["atr"]*cfg.stopATR*100)
    start=m.next_slot(item["asof"]+m.BUFFER)
    if px<cfg.minPrice*100 or not 0<gap<px or rows[0]["time"]!=start:
        return None
    b=paper.blank()
    req=paper.Ticket(symbol=item["symbol"],side="buy",qty=1,limit=px/100,
                     stop=(px-gap)/100,target=(px+math.ceil(gap*cfg.reward))/100)
    o=paper.place(b,req,px/100,start)
    path=[]
    for i,r in enumerate(rows):
        if r["time"]!=o["after"]:
            return None
        if o["side"]=="buy" and (i>=cfg.ttlBars or m.et(r["time"]).date()!=m.et(start).date()):
            return None
        paper.step(b,o,r)
        if b["trades"]:
            path.append(r)
        if not b["orders"]:
            break
    if not path or b["trades"][0]["side"]!="buy":
        return None
    if b["orders"]:
        paper.trade(b,o,paper.cents(path[-1]["close"]),path[-1],"时间到")
    t=b["trades"][-1]
    return example(ctx,"历史练习",b["trades"][0]["price"],o["stop"],o["target"],
                   t["price"],t["reason"],path)


def practice(doc,cfg,last,now):
    """Freeze both timeframes before looking at the next 13 complete trading bars."""
    if doc.get("source")=="TWS Demo" or doc["received"]>now+5:
        return [],last,0
    rows=m.bars(doc,"30m")
    days=[row["end"] for row in m.bars(doc,"1d")]
    found=[]
    count=0
    for i in range(max(24,len(rows)-390),len(rows)-HORIZON-1):
        candle=rows[i]
        at=candle["end"]
        if at<=last or candle["time"]!=m.DAYS[m.et(at).date()][0]:
            continue
        n=bisect_right(days,at)
        if n<25:
            continue
        item=selection.features(doc,len(rows)-1-i,len(days)-n)
        if item["asof"]!=at:
            continue
        card=drill(item,rows[i+2:i+2+HORIZON],cfg)
        if card:
            found.append(card)
        count+=1
        last=at
    return found,last,count


def batch(names,cfg,cursors,now,valid,progress):
    new=[]
    skipped=[]
    attempts=0
    for name in dict.fromkeys(names):
        if not valid():
            raise m.Problem("本轮本地练习已停止。")
        sym=m.symbol(name)
        progress("历史练习 · "+sym)
        try:
            paths=[f for f in (m.LOCAL/(sym+".json"),selection.CACHE/(sym+".json")) if f.exists()]
            if not paths:
                skipped.append(sym)
                continue
            doc=max((json.loads(f.read_text(encoding="utf-8")) for f in paths),key=lambda x:x["received"])
            if doc["symbol"]!=sym:
                raise m.Problem("缓存合约不符。")
            key=str(doc["conid"])
            cards,cursors[key],n=practice(doc,cfg,cursors.get(key,0),now)
            attempts+=n
            new.extend(cards)
        except (OSError,ValueError,TypeError,KeyError,m.Problem,ArithmeticError):
            skipped.append(sym)
    return sorted(new,key=lambda x:x["known"]),attempts,skipped


def summary(d):
    cards=d.get("cards",[])
    archive=d.get("archive",[])
    all_cards=cards+archive
    recent=sorted(cards,key=lambda x:x["known"],reverse=True)[:8]
    return dict(active=len(cards),archived=len(archive),drills=sum(x["source"]=="历史练习" for x in all_cards),
                settled=sum(x["source"]=="模拟平仓" for x in all_cards),cycles=dict(Counter(x["cycle"] for x in cards)),
                recent=[{k:x[k] for k in ("symbol","cycle","source","result","outcome","known")} for x in recent],
                attempts=d.get("trials",0),last=d.get("practiceAt",0),skipped=d.get("practiceSkipped",[]),
                review=d.get("review"),reviewSpend=d.get("reviewSpend",0))
