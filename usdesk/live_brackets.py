"""Broker-held protection. Imported only by the two interactive order utilities."""
import asyncio
from copy import deepcopy
from decimal import Decimal
import hashlib
import time

from ib_async import LimitOrder, StopOrder
from . import live_limits as limits, market as m, broker_history
from .market import Problem

AI_CLIENT=8784
WORKING=("Submitted","PreSubmitted")


def fingerprint(account):
    return hashlib.sha256(("usdesk/account/"+account).encode()).hexdigest()


def build(ib,p,parent):
    """Do not release the parent until TWS has both GTC exit orders."""
    if (p.mode!="LIVE" or p.action!="BUY" or not p.stop or not p.target or
            parent.whatIf or parent.action!="BUY" or not parent.account or parent.totalQuantity!=p.qty):
        raise Problem("无法建立保护单。")
    p.check(time.time())
    first,profit,loss=[ib.client.getReqId() for _ in range(3)]
    if not 0<first<profit<loss:
        raise Problem("IBKR 委托编号异常。")
    parent.orderId=first
    parent.transmit=False
    common=dict(account=parent.account,tif="GTC",outsideRth=False,parentId=first,
                ocaGroup="USD"+p.ref,ocaType=2)
    tp=LimitOrder("SELL",p.qty,Decimal(p.target)/100,orderId=profit,
                  orderRef=parent.orderRef+"T",transmit=False,**common)
    sl=StopOrder("SELL",p.qty,Decimal(p.stop)/100,orderId=loss,
                 orderRef=parent.orderRef+"S",transmit=True,**common)
    return parent,tp,sl


def perm(t):
    return t.orderStatus.permId or t.order.permId


def accepted(trades):
    if len(trades)!=3:
        return False
    ids=[perm(t) for t in trades]
    return (all(i and i>0 for i in ids) and len(set(ids))==3 and
            trades[0].orderStatus.status in (*WORKING,"Filled") and
            all(t.orderStatus.status in WORKING for t in trades[1:]))


def remember(p,account,trades):
    parent,tp,sl=trades
    with limits.transaction() as db:
        db.execute("""INSERT INTO brackets
            (ref,owner,parent,tp,sl,tp_perm,sl_perm,target,stop,filled,status,updated)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (p.ref,fingerprint(account),parent.order.orderId,tp.order.orderId,sl.order.orderId,
             perm(tp),perm(sl),p.target,p.stop,int(parent.orderStatus.status=="Filled"),
             "Working",int(time.time())))


def note_fill(trade,account):
    """Remember a late full parent fill across TWS's daily execution-history reset."""
    o=trade.order
    if (o.account!=account or o.clientId!=AI_CLIENT or o.action!="BUY" or
            trade.orderStatus.status!="Filled" or trade.orderStatus.filled!=o.totalQuantity):
        return
    with limits.transaction() as db:
        db.execute("""UPDATE brackets SET filled=1, updated=? WHERE owner=? AND parent=? AND
            ref IN (SELECT ref FROM exposure WHERE scope='AI' AND 'USDesk'||ref=?
            AND perm=? AND conid=? AND qty=?)""",(int(time.time()),fingerprint(account),o.orderId,
            o.orderRef,perm(trade),trade.contract.conId,int(o.totalQuantity)))


def active(account):
    with limits.transaction() as db:
        return [dict(row) for row in db.execute("""SELECT e.symbol,e.day,e.conid,e.perm,e.qty,b.*
          FROM brackets b JOIN exposure e USING(ref) WHERE e.scope='AI' AND e.side='BUY'
          AND e.state IN ('Submitted','PreSubmitted','Filled') AND b.owner=? AND b.status!='Closed'""",
          (fingerprint(account),))]


def update(r,state,note,basis=None,*,price=None):
    with limits.transaction() as db:
        changed=db.execute("""UPDATE brackets SET status=?,note=?,updated=?,
            basis=COALESCE(?,basis),target=COALESCE(?,target) WHERE ref=? AND status=?""",
            (state,note,int(time.time()),basis,price,r["ref"],r["status"]))
        if changed.rowcount!=1:
            raise Problem("保护单状态已变更，请核对 TWS。")
    r["status"]=state


def matches(t,r,account,key):
    # Use TWS's own snapshot, never a mutable local order request.
    o=t.serverOrder
    if not o:
        return False
    which="T" if key=="tp" else "S"
    kind,level=("LMT",o.lmtPrice) if key=="tp" else ("STP",o.auxPrice)
    c=t.contract
    return (c.conId==r["conid"] and c.currency=="USD" and c.secType=="STK" and
        m.symbol(c.symbol)==r["symbol"] and t.orderStatus.status in WORKING and
        t.orderStatus.filled==0 and t.orderStatus.remaining==r["qty"] and
        o.orderId==r[key] and o.permId==r[key+"_perm"] and o.parentId==r["parent"] and
        o.orderRef=="USDesk"+r["ref"]+which and o.clientId==AI_CLIENT and o.account==account and
        o.action=="SELL" and o.orderType==kind and o.tif=="GTC" and not o.outsideRth and
        o.ocaGroup=="USD"+r["ref"] and o.ocaType==2 and not o.whatIf and
        o.totalQuantity==r["qty"] and Decimal(str(level))*100==r["target" if key=="tp" else "stop"])


def executions(r,fills,account):
    seen=set()
    count=Decimal(0)
    for f in fills:
        e=f.execution
        if e.acctNumber!=account or f.contract.conId!=r["conid"] or e.execId in seen:
            continue
        if (not e.execId or e.permId!=r["perm"] or e.side!="BOT" or
                e.orderRef!="USDesk"+r["ref"] or not Decimal(str(e.shares))>0):
            raise Problem("发现其他交易或部分卖出，需人工核对。")
        count+=Decimal(str(e.shares))
        seen.add(e.execId)
    if count not in (0,r["qty"]) or (not r["filled"] and count!=r["qty"]):
        raise Problem("缺少完整的 AI 买入成交证明。")


def reconcile(rows,positions,orders,fills,account,day):
    """Return only exact whole AI lots, matched to both original broker-side exits."""
    lots={}
    for r in rows:
        if r["status"]=="Changing":
            raise Problem("保护单修改结果未知。")
        if r["owner"]!=fingerprint(account) or r["day"]>day:
            raise Problem("账户或交易日不符。")
        cid=r["conid"]
        pos=[p for p in positions if p.contract.conId==cid and p.position]
        legs=[t for t in orders if t.contract.conId==cid]
        if not pos:
            if not legs:
                if r["day"]<day or r["status"] in ("Owned","Exiting"):
                    update(r,"Closed","未查见持仓及挂单")
                continue
            if (r["day"]==day and r["status"]=="Working" and not r["filled"] and
                    any(t.order.orderRef=="USDesk"+r["ref"] and perm(t)==r["perm"] for t in legs)):
                continue
            raise Problem("保护单与库存不匹配，请到 TWS 核对。")
        if len(pos)!=1 or len(legs)!=2 or r["symbol"] in lots:
            raise Problem("持仓或保护单数量异常，暂停自主交易。")
        p=pos[0]
        basis=Decimal(str(p.avgCost))
        if (p.account!=account or p.contract.currency!="USD" or p.contract.secType!="STK" or
                m.symbol(p.contract.symbol)!=r["symbol"] or Decimal(str(p.position))!=r["qty"] or
                not basis.is_finite() or basis<=0 or (r["basis"] and basis!=Decimal(r["basis"]))):
            raise Problem("持仓、成本或账户有变化，拒绝接管。")
        executions(r,fills,account)
        pair={key:next((t for t in legs if matches(t,r,account,key)),None) for key in ("tp","sl")}
        if not all(pair.values()):
            raise Problem("两张保护单未通过核验，保留券商现状并暂停。")
        if r["status"]=="Working":
            update(r,"Owned","已核对持仓及双向保护",str(basis))
            with limits.transaction() as db:
                db.execute("UPDATE brackets SET filled=1 WHERE ref=?",(r["ref"],))
        lots[r["symbol"]]=(r,pair)
    return lots


async def inspect(ib,account,day):
    rows=active(account)
    if not rows:
        return {}
    orders=await asyncio.wait_for(ib.reqAllOpenOrdersAsync(),10)
    fills=await asyncio.wait_for(ib.reqExecutionsAsync(),10)
    positions=await asyncio.wait_for(ib.reqPositionsAsync(),10)
    if any(x is None for x in (orders,fills,positions)):
        raise Problem("未收到完整的 IBKR 核对数据。")
    broker_history.observe(fills,account)
    return reconcile(rows,positions,orders,fills,account,day)


async def exit_at_bid(ib,token,account,day,item,px,expected):
    """Reprice the existing OCA profit leg only. Never cancel the stop or add a third sell."""
    obtained=time.monotonic()
    stamp=await asyncio.wait_for(ib.reqCurrentTimeAsync(),5)
    if not stamp.tzinfo or abs(time.time()-stamp.timestamp())>20:
        raise Problem("券商时钟偏差过大。")
    lots=await inspect(ib,account,day)
    if item["symbol"] not in lots:
        raise Problem("未找到可复核的 AI 持仓。")
    r,pair=lots[item["symbol"]]
    if (time.monotonic()-obtained>5 or r["status"]!="Owned" or (r["conid"],r["qty"])!=expected or item["conid"]!=r["conid"]
            or not r["stop"]<px*100<r["target"]):
        raise Problem("持仓已变化或价格已触及保护范围，请核对原有委托。")
    take=pair["tp"]
    order=deepcopy(take.serverOrder)
    order.lmtPrice=px
    order.transmit=True
    # Journal before the network call. Uncertain results block another attempt on restart.
    with limits.transaction() as db:
        limits.verify(db,token,"AI")
        if r["day"]!=day and limits.parameters(db).overnight!="review":
            raise Problem("隔夜策略仅保留券商保护。")
        changed=db.execute("""UPDATE brackets SET status='Changing',note='核对改价回报',updated=?
            WHERE ref=? AND status='Owned' AND target=?""",(int(time.time()),r["ref"],r["target"]))
        if changed.rowcount!=1:
            raise Problem("该持仓已操作。")
    r["status"]="Changing"
    with limits.transaction() as db:
        limits.verify(db,token,"AI")
        now=time.time()
        if (time.monotonic()-obtained>6 or not ib.isConnected() or ib.managedAccounts()!=[account] or not m.clock(now)["open"]
                or m.et(now).date().isoformat()!=day or item["asof"]!=m.last_due(now)+1800
                or not all(matches(t,r,account,k) for k,t in pair.items())):
            raise Problem("行情、授权或保护单变化，请核对 TWS。")
        ib.placeOrder(take.contract,order)
    after={**r,"target":int(px*100)}
    for _ in range(12):
        await asyncio.sleep(.25)
        orders=await asyncio.wait_for(ib.reqAllOpenOrdersAsync(),5)
        legs=[t for t in orders if t.contract.conId==r["conid"]]
        if take.orderStatus.status=="Filled" and perm(take)==r["tp_perm"] and take.orderStatus.filled==r["qty"]:
            update(r,"Exiting","退出单已成交，待核对持仓",price=after["target"])
            return
        if len(legs)==2 and all(any(matches(t,after,account,k) for t in legs) for k in ("tp","sl")):
            update(r,"Exiting","已确认原限价单改价，等待成交",price=after["target"])
            return
    raise Problem("改价未确认。勿重复发送，请到 TWS 核对。")
