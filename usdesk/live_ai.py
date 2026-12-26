"""One opt-in real session. Never imported or started by the web service.

Runs in its own interactive terminal only. Each permitted session ends at a
particular US close and reads fresh data. Simulation signals are not inputs.
"""
import asyncio
from bisect import bisect_right
from datetime import datetime
from decimal import Decimal, ROUND_DOWN, ROUND_UP
import json
import logging
import math
import sys
import time

from ib_async import IB, StartupFetch, Stock
from . import live_limits as limits, live_brackets as brackets, market as m, selection, robot
from . import schedules as queue, tickets, schedule_review as runner
from . import broker_history
from .review import verify_account
from .market import Problem


def settings():
    path=m.LOCAL/"ai_simulation.json"
    raw=json.loads(path.read_text(encoding="utf-8"))["settings"] if path.exists() else {}
    return robot.Settings.saved(raw)


def inputs():
    path=m.LOCAL/"symbols.list"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else ["AAPL","NVDA","MSFT","SPY"]


def allocate_call(day,bar,calls):
    with limits.transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS live_scans(day TEXT, bar INTEGER PRIMARY KEY)")
        if db.execute("SELECT COUNT(*) FROM live_scans WHERE day=?",(day,)).fetchone()[0]>=calls:
            return False
        return bool(db.execute("INSERT OR IGNORE INTO live_scans VALUES(?,?)",(day,bar)).rowcount)


def authorization_window(now,number):
    i=bisect_right(m.CLOSES,now)
    if not 1<=number<=5 or i+number>len(m.CLOSES):
        raise Problem("实盘授权天数超出范围。")
    return robot.today(m.OPENS[i]),m.CLOSES[i+number-1]


def quote(t,now):
    kind=getattr(t.marketDataType,"value",t.marketDataType)
    stamp=t.lastTimestamp
    if (kind!=1 or not isinstance(stamp,datetime) or stamp.tzinfo is None or not 0<=now-stamp.timestamp()<=90
            or not t.time or not 0<=now-t.time.timestamp()<=8):
        raise Problem("缺少实时且足够新的成交与买卖报价，停止本轮。")
    if not all(v is not None and math.isfinite(v) and v>0 for v in (t.bid,t.ask,t.bidSize,t.askSize)):
        raise Problem("双边报价不完整。")
    bid,ask=Decimal(str(t.bid)),Decimal(str(t.ask))
    if bid>ask or ask/bid>Decimal("1.005"):
        raise Problem("价差超过 0.5% 或报价交叉。")
    return bid,ask


async def prices(ib,item):
    c=Stock(item["symbol"].replace("."," "),"SMART","USD",conId=item["conid"])
    ib.reqMarketDataType(1)
    t=ib.reqMktData(c,snapshot=False,regulatorySnapshot=False)
    try:
        for _ in range(24):
            await asyncio.sleep(.25)
            if t.bid and t.ask and t.lastTimestamp:
                break
        return quote(t,time.time())
    finally:
        ib.cancelMktData(c)


def size(cfg,action,item,bid,ask,holdings,protection=None):
    if action=="SELL":
        cid,qty=holdings.get(item["symbol"],(0,0))
        if cid!=item["conid"] or qty<=0:
            raise Problem("无法核实 AI 持股，已阻止卖出。")
        return qty,bid.quantize(Decimal(".01"),rounding=ROUND_DOWN)
    if action!="BUY" or item["symbol"] in holdings or len(holdings)>=cfg.maxPositions:
        raise Problem("已持有该股或达到最大持仓数。")
    px=ask.quantize(Decimal(".01"),rounding=ROUND_UP)
    if px<cfg.minPrice or abs(float(px)/item["price"]-1)>.01:
        raise Problem("低于最低股价或与参考收盘偏离超过 1%。")
    stop,_=(protection or limits.Protection()).prices(px)
    gap=int(px*100)-stop
    if not 0<gap<int(px*100):
        raise Problem("无法计算计划风险。")
    qty=min(math.floor(cfg.cap*cfg.singlePct)//int(px*100),
            math.floor(cfg.cap*cfg.riskPct)//gap,(cfg.cap*100-500)//int(px*100),100000)
    if qty<1:
        raise Problem("额度或风险预算不足一股。")
    return qty,px


async def inventory(ib,day,account):
    lots=await brackets.inspect(ib,account,day)
    return {symbol:(r["conid"],r["qty"]) for symbol,(r,_) in lots.items()}


async def execute_signal(ib,token,account,day,cfg,item,action,holdings):
    cap=limits.checked(token,"AI")
    if cap!=cfg.cap or verify_account(ib.managedAccounts(),"LIVE")!=account:
        raise Problem("账户或额度已变更。")
    bid,ask=await prices(ib,item)
    protection=limits.Protection(**limits.info()["protection"])
    qty,px=size(cfg,action,item,bid,ask,holdings,protection)
    if action=="SELL":
        await brackets.exit_at_bid(ib,token,account,day,item,px,(item["conid"],qty))
        return
    draft=tickets.Draft(mode="LIVE",action=action,symbol=item["symbol"],qty=qty,price=str(px))
    plan=queue.pending(queue.immediate(draft,item,automatic=True)["ref"])

    async def verify_final(p,acct,positions,fee):
        limits.checked(token,"AI")
        if acct!=account or not m.clock(time.time())["open"] or robot.today(time.time())!=day:
            raise Problem("账户或交易时段已改变。")
        if fee>max(Decimal("5"),p.value*Decimal(".01")):
            raise Problem("预估手续费过高。")
        if any(x.contract.conId==p.conid and x.position for x in positions):
            raise Problem("已有该股持仓，未发送。")
        bid2,ask2=await prices(ib,item)
        if (abs(ask2/px-1)>Decimal(".005")
                or item["asof"]!=m.last_due(time.time())+1800):
            raise Problem("实时报价或决策时点已变更。")

    try:
        state=await runner.authorize(ib,plan,None,token,verify_final)
        if state not in ("PreSubmitted","Submitted","Filled"):
            raise Problem("回报未确认，本次会话结束，必须先核对 TWS。")
    except Exception:
        try:
            queue.discard(plan.ref)
        except Problem:
            pass
        raise


async def scan(ib,token,account,day,cfg,bar):
    def valid():
        return (limits.checked(token,"AI")==cfg.cap and ib.isConnected() and
                verify_account(ib.managedAccounts(),"LIVE")==account and robot.today(time.time())==day
                and m.clock(time.time())["open"] and m.last_due(time.time())==bar)
    if not valid():
        raise Problem("实盘会话失效。")
    holdings=await inventory(ib,day,account)
    policy=limits.Protection(**limits.info()["protection"])
    monitored={r["symbol"]:r for r in brackets.active(account)
               if r["status"]=="Owned" and (r["day"]==day or policy.overnight=="review")}
    required={s:v[0] for s,v in holdings.items() if s in monitored}
    docs,_,_=await asyncio.to_thread(selection.collect,required,inputs(),cfg,True,valid,print,live=True)
    if not docs or not set(required).issubset(docs) or any(doc.get("historyDelayed") for doc in docs.values()):
        raise Problem("无法确认全套行情时效。检查 TWS 实时数据权限。")
    features=[]
    for s,doc in docs.items():
        item=selection.features(doc)
        if item["asof"]==bar+1800 and (s in required or item["price"]>=cfg.minPrice):
            features.append({**item,"venue":doc["venue"]})
    if not valid() or not features or not set(required).issubset({i["symbol"] for i in features}):
        raise Problem("无有效候选，停止实盘分析。")
    await prices(ib,features[0])
    if not valid():
        raise Problem("报价期间实盘会话或行情变化，未调用模型。")
    if not allocate_call(day,bar,cfg.calls):
        print("该时点已分析或达到当日上限，跳过本次。")
        return
    focus=[i for i,item in enumerate(features,1) if item["symbol"] in required]
    model=cfg.decision_model()
    report,_=await asyncio.to_thread(selection.evaluate,features,model,False,live=True,focus=focus)
    if not valid():
        raise Problem("分析期间条件改变，已作废。")
    broker_history.decision(model,report,features,bar)
    used={a["conid"] for a in limits.ai_attempts(day) if a["side"]=="BUY"}
    for decision in report.picks:
        symbol=features[decision.id-1]["symbol"]
        if symbol in required:
            brackets.update(monitored[symbol],"Owned",
                ("走弱，核对退出条件" if decision.action=="EXIT" else "继续持有")+" · "+decision.reason)
    exits=False
    for decision in sorted(report.picks,key=lambda v:v.action!="EXIT"):
        f=features[decision.id-1]
        if decision.action=="EXIT" and f["symbol"] in required:
            if not valid():
                raise Problem("本轮行情或授权已变更。")
            await execute_signal(ib,token,account,day,cfg,f,"SELL",holdings)
            exits=True
        if not exits and decision.action=="BUY" and f["conid"] not in used and f["symbol"] not in holdings:
            await execute_signal(ib,token,account,day,cfg,f,"BUY",holdings)
            return
    print("已处理退出信号，查看 TWS 核对实际成交。" if exits else "未发现可执行信号。")


async def run_session(ask):
    info=limits.info()
    if info["active"] or info["unknown"]:
        raise Problem("已有会话或待核对的实盘委托。")
    cfg=settings().model_copy(update={"cap":info["cap"]})
    now=time.time()
    policy=limits.Protection(**info["protection"])
    first,closing=authorization_window(now,policy.sessions)
    last=robot.today(closing)
    print("【实盘 AI 授权】美东交易日",first,"至",last,"共",policy.sessions,"日，到期",queue.local_time(closing,queue.AU))
    print("实盘美元上限",cfg.cap,"单股不超过",cfg.singlePct,"% 模型",cfg.decision_model())
    print("间隔",cfg.interval,"分钟，独立于模拟，每日最多调用",cfg.calls,"次，使用 Claude 额度。")
    print("允许自主选股及 ETF 并真实买卖。只管理能核实的本程序 AI 持股。")
    print("隔夜持股", "可按行情改价退出" if policy.overnight=="review" else "仅保留原有保护单")
    print("按买入限价设常规时段 GTC 止损市价单",policy.stopPct,"% · 止盈限价单",policy.targetPct,"%")
    print("不盘后触发，不自动清仓，止损价不保证。关闭或锁定不会撤销已发委托。")
    print("按 Ctrl+C 或在设置锁定可阻止后续提交。仅限本次窗口，禁止共享账户或并行交易。")
    phrase=f"AI LIVE {first} {last} {cfg.cap} {policy.overnight}"
    if ask("仅在同意本次连接和交易范围后输入 "+phrase+"，回车取消 > ")!=phrase:
        raise Problem("已取消，未连接。")
    with limits.permit("AI",info["revision"],closing) as token:
        ib=IB()
        ib.RaiseRequestErrors=True
        try:
            await ib.connectAsync("127.0.0.1",7496,clientId=brackets.AI_CLIENT,timeout=6,readonly=False,fetchFields=StartupFetch(0))
            acct=verify_account(ib.managedAccounts(),"LIVE")
            final=f"CONFIRM {acct[-4:]} {phrase}"
            print("真实账户尾号",acct[-4:],"确认后本时段不再逐笔询问。")
            if await asyncio.to_thread(ask,"确认本次自主交易请输入 "+final+" > ")!=final:
                raise Problem("已取消。")
            def on_status(trade):
                brackets.note_fill(trade,acct)
            def on_execution(trade,fill):
                broker_history.observe([fill],acct)
            ib.orderStatusEvent+=on_status
            ib.execDetailsEvent+=on_execution
            d=robot.new(cfg)
            while time.time()<closing-30:
                limits.checked(token,"AI")
                if not ib.isConnected() or verify_account(ib.managedAccounts(),"LIVE")!=acct:
                    raise Problem("连接或账户变化，停止。")
                now=time.time()
                day=robot.today(now)
                if first<=day<=last and m.clock(now)["open"] and robot.window(d,now)[1]:
                    d["lastBar"]=m.last_due(now)
                    await scan(ib,token,acct,day,cfg,d["lastBar"])
                await asyncio.sleep(5)
        finally:
            ib.disconnect()


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    try:
        if not sys.stdin.isatty() or not sys.stdout.isatty() or len(sys.argv)!=1:
            raise Problem("需由本人从本地交互终端启动。")
        asyncio.run(run_session(input))
    except Problem as exc:
        print(exc)
    except (KeyboardInterrupt,Exception):
        print("实盘会话已停止，核对 TWS 委托和成交，不要重复提交。")
