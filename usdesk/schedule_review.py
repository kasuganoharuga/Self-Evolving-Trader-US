"""Interactive, one-shot authorization for an IBKR-held GAT + GTD limit order.

This process never listens on a port. It is not imported by the web application.
"""
import asyncio
from contextlib import nullcontext
from decimal import Decimal
import logging
import sys
import time

from ib_async import IB, LimitOrder, StartupFetch

from . import schedules as queue, live_limits as limits, live_brackets as brackets, broker_history
from .market import Problem
from .review import verify_account, verify_contract, contract_for, verify_funds, check_preview

PORTS={"PAPER":7497, "LIVE":7496}
CLIENT_ID=8782


def order_for(plan,account,*,preview):
    plan.check(time.time())
    if verify_account([account],plan.mode)!=account:
        raise Problem("账户与预约不一致。")
    if plan.immediate:
        return LimitOrder(plan.action,plan.qty,Decimal(plan.price),account=account,tif="DAY",
                          outsideRth=False,transmit=True,whatIf=preview,orderRef="USDesk"+plan.ref)
    return LimitOrder(plan.action,plan.qty,Decimal(plan.price),account=account,
                      tif="GTD",outsideRth=False,transmit=True,whatIf=preview,
                      goodAfterTime=queue.wire_time(plan.start),goodTillDate=queue.wire_time(plan.end),
                      orderRef="USDesk"+plan.ref)


def current(ib,plan,account):
    plan.check(time.time())
    if not ib.isConnected() or verify_account(ib.managedAccounts(),plan.mode)!=account:
        raise Problem("连接中断或账户发生变化。")
    if queue.pending(plan.ref)!=plan:
        raise Problem("预约参数已改变，请重新复核。")


async def server_clock(ib,p):
    stamp=await asyncio.wait_for(ib.reqCurrentTimeAsync(),5)
    if stamp.tzinfo is None or abs(stamp.timestamp()-time.time())>20:
        raise Problem("本机与 IBKR 时钟偏差过大，请先同步系统时间。")
    p.check(stamp.timestamp())


async def portfolio_check(ib,p,account,fee):
    current(ib,p,account)
    orders=await asyncio.wait_for(ib.reqAllOpenOrdersAsync(),10)
    positions=await asyncio.wait_for(ib.reqPositionsAsync(),10)
    values=[]
    if p.action=="BUY":
        # Explicitly refresh before each check. accountSummaryAsync alone can return a cache.
        await asyncio.wait_for(ib.reqAccountSummaryAsync(),10)
        values=await asyncio.wait_for(ib.accountSummaryAsync(account),10)
    verify_funds(p,account,orders,positions,values,fee)
    return orders,positions,values


def show(p):
    d=queue.describe(p)
    print("\n", "【真实资金 LIVE】" if p.mode=="LIVE" else "【IBKR 模拟 PAPER】",p.ref)
    print(p.symbol,p.venue,"合约",p.conid,"买入" if p.action=="BUY" else "卖出",
          p.qty,"股，美元限价",p.price,"名义金额 USD",d["amount"])
    print("墨尔本", *d["aus"],sep="  ")
    print("纽约  ", *d["ny"],sep="  ")
    print("即时 DAY 限价单，确认后立即送入市场。" if p.immediate else "常规时段限价单，开始前由 IBKR 持有，到期取消未成交部分。")
    if p.stop:
        print(f"附带常规时段 GTC 止损市价单 {p.stop/100:.2f} 和止盈限价单 {p.target/100:.2f}。")
        print("以买入限价为基准，跳空可能穿过止损，部分成交和保护状态须到 TWS 核实。")
    else:
        print("本笔不附带保护单。")
    print("确认后立即把委托发送至 IBKR，不承诺成交，无须夜间再次确认。")
    print("复核码失效时间",queue.local_time(p.expires,queue.AU))
    print("如需撤单，请到 TWS 操作。关闭本程序不会撤销已提交的委托。")


def challenge(p,account):
    start=queue.local_time(p.start,queue.AU)[:16].replace("-","").replace(":","").replace(" ","-")
    end=queue.local_time(p.end,queue.AU)[11:16].replace(":","")
    return (f"{p.mode} {account[-4:]} {p.action} {p.symbol} {p.qty} {p.price} "
            f"{start}-{end} {p.ref}"+(f" SL{p.stop/100:.2f} TP{p.target/100:.2f}" if p.stop else ""))


async def submit_once(ib,p,contract,order,secret,positions,fee):
    scope="AI" if p.automatic else p.ref
    live=p.mode=="LIVE"
    if live:
        limits.preview(p,secret,scope,order.account,positions,fee)
    batch=brackets.build(ib,p,order) if p.stop else (order,)
    # Commit before crossing the network boundary. Even unclean exits cannot replay a claim.
    queue.claim(p)
    try:
        if live:
            limits.reserve(p,secret,scope,order.account,positions,fee)
        with limits.sending(p,secret,scope) if live else nullcontext():
            trades=[ib.placeOrder(contract,leg) for leg in batch]
            trade=trades[0]
        deadline=time.monotonic()+15
        while ib.isConnected() and time.monotonic()<deadline:
            status=trade.orderStatus
            name=status.status
            perm=status.permId or trade.order.permId
            if p.stop:
                if any(t.orderStatus.status in ("Cancelled","ApiCancelled","Inactive") for t in trades):
                    break
                if not brackets.accepted(trades):
                    await asyncio.sleep(.2)
                    continue
                brackets.remember(p,order.account,trades)
                print("已收到双向保护委托编号，需在 TWS 核对后续状态和实际成交量。")
            if name in ("Cancelled","ApiCancelled","Inactive") or (
                    name in ("PreSubmitted","Submitted","Filled") and perm and perm>0):
                if live:
                    limits.record(p,name,perm or None)
                queue.receipt(p,name,trade.order.orderId,perm or None)
                if live:
                    for leg in trades:
                        broker_history.observe(getattr(leg,"fills",None),order.account)
                print("首次回报",name,"委托号",trade.order.orderId,"永久编号",perm or "尚未返回")
                print("请在 TWS 逐项核对开始时间、到期时间和最新状态。")
                return name
            await asyncio.sleep(.2)
    except Exception:
        pass
    print("发送结果未确认，禁止自动重试。请在 TWS 查找",order.orderRef,"并核对委托及成交。")
    return "Unknown"


async def authorize(ib,p,ask,secret=None,automatic_check=None):
    scope="AI" if p.automatic else p.ref
    live=p.mode=="LIVE"
    if p.automatic and (not live or not p.immediate or automatic_check is None):
        raise Problem("自动委托需要独立实盘会话。")
    if live:
        limits.checked(secret,scope)
    account=verify_account(ib.managedAccounts(),p.mode)
    current(ib,p,account)
    await server_clock(ib,p)
    contract=contract_for(p)
    details=await asyncio.wait_for(ib.reqContractDetailsAsync(contract),10)
    verify_contract(details,p)
    orders,positions,values=await portfolio_check(ib,p,account,Decimal(0))
    current(ib,p,account)
    if live:
        limits.preview(p,secret,scope,account,positions,Decimal(0))
    preview=order_for(p,account,preview=True)
    estimate=await asyncio.wait_for(ib.whatIfOrderAsync(contract,preview),15)
    fee=check_preview(estimate)
    verify_funds(p,account,orders,positions,values,fee)
    current(ib,p,account)
    if live:
        limits.preview(p,secret,scope,account,positions,fee)
    before=time.monotonic()
    if not p.automatic:
        show(p)
        print("账户尾号",account[-4:],"IBKR 预估费用 USD",fee,"实际费用可能不同。")
        code=challenge(p,account)
        typed=await asyncio.to_thread(ask,"限 90 秒，按原样输入下行文字即授权本笔委托。回车放弃。\n"+code+"\n> ")
        if typed!=code or time.monotonic()-before>=90:
            raise Problem("未准确确认或已超时，未发送。")
    _,positions,_=await portfolio_check(ib,p,account,fee)
    await server_clock(ib,p)
    if p.automatic:
        await automatic_check(p,account,positions,fee)
    current(ib,p,account)
    if time.monotonic()-before>=90:
        raise Problem("最终复核已超时，未发送。")
    order=order_for(p,account,preview=False)
    return await submit_once(ib,p,contract,order,secret,positions,fee)


async def run(ref,ask):
    p=queue.pending(ref)
    if p.automatic:
        raise Problem("自动策略草稿不能手工转发。")
    show(p)
    policy=limits.info() if p.mode=="LIVE" else None
    unlock=f"LIVE {policy['cap']} {p.ref}" if policy else "PAPER"
    if policy:
        limits.check_amount(p,policy["cap"])
        print("独立实盘额度 USD",policy["cap"],"，仅为本笔开启复核，程序退出即锁定。")
    print("本步骤将连接本机 TWS",PORTS[p.mode],"，核对账户、持仓、现金和挂单，并请求 WhatIf 预检。")
    print("仅为本笔使用。请勿在不可信的本机软件运行时开放 TWS 交易权限。")
    if ask(f"输入 {unlock} 同意本次连接及预检，回车退出 > ")!=unlock:
        raise Problem("已退出，未连接。")
    if queue.pending(ref)!=p:
        raise Problem("预约已改变。")
    with limits.permit(p.ref,policy["revision"],p.expires) if policy else nullcontext() as secret:
        ib=IB()
        ib.RaiseRequestErrors=True
        try:
            await ib.connectAsync("127.0.0.1",PORTS[p.mode],clientId=CLIENT_ID,timeout=6,
                                  readonly=False,fetchFields=StartupFetch(0))
            return await authorize(ib,p,ask,secret)
        finally:
            ib.disconnect()


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty() or len(sys.argv)!=1:
        raise Problem("请双击 schedule_ibkr_order.bat，在本机交互窗口复核。")
    ref=input("输入以 S 开头的预约复核码，回车退出 > ").strip().upper()
    if ref:
        asyncio.run(run(ref,input))


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Problem as exc:
        print(exc)
    except (Exception,KeyboardInterrupt):
        print("操作中止。检查 TWS 权限、连接和预约记录。若已作出最终确认，先到 TWS 核对，切勿重发。")
