"""Interactive-only TWS order review. This module is not imported by the web server."""
import asyncio
from decimal import Decimal, InvalidOperation
import logging
import re
import sys
import time

from ib_async import IB, Stock, LimitOrder, StartupFetch
from . import tickets
from .market import Problem

PORT = {"PAPER":7497}


def verify_account(ids,mode):
    pattern = r"DU[0-9]+" if mode=="PAPER" else r"U[0-9]+"
    if (mode not in ("PAPER","LIVE") or len(ids)!=1 or not re.fullmatch(pattern,ids[0])
            or not int(ids[0].lstrip("DU"))):
        raise Problem("账户类型与草稿不符，或有多个账户。请在 TWS 中人工处理。")
    return ids[0]


def contract_for(t):
    return Stock(t.symbol.replace("."," "),"SMART","USD",conId=t.conid)


def make_order(t,account):
    return LimitOrder(t.action,t.qty,float(t.price),account=account,tif="DAY",
                      outsideRth=False,orderRef="USDesk"+t.ref,transmit=True)


def verify_contract(details,t):
    if len(details)!=1:
        raise Problem("无法确定唯一合约。")
    c=details[0].contract
    if (c.secType,c.currency,c.conId,c.symbol.replace(" ","."),c.primaryExchange)!=(
            "STK","USD",t.conid,t.symbol,t.venue):
        raise Problem("券商合约与工作台不一致。")


def verify_window(t):
    if t.mode not in PORT:
        raise Problem("普通复核码限 Paper。实盘预约须在专用程序逐笔确认。")
    if not t.current():
        raise Problem("复核超时。")


def verify_funds(t,account,orders,positions,values,fee):
    if orders is None or positions is None:
        raise Problem("无法确认券商挂单或持仓。")
    for trade in orders:
        if trade.order.orderRef=="USDesk"+t.ref or trade.contract.conId==t.conid:
            raise Problem("该品种已有活动委托，请先在券商端核对。")
        if t.action=="BUY" and trade.order.action=="BUY":
            raise Problem("另有买单占用资金，请先核对。")
    held=sum(Decimal(str(p.position)) for p in positions
             if p.account==account and p.contract.conId==t.conid)
    if not Decimal(held).is_finite() or held<0:
        raise Problem("账户存在异常或空头持仓。")
    if t.action=="SELL" and held<t.qty:
        raise Problem("可核实的持股不足，禁止做空。")
    if t.action=="BUY":
        usd=[Decimal(str(v.value)) for v in values if v.account==account and
             v.currency=="USD" and v.tag in ("SettledCash","CashBalance","TotalCashBalance")]
        if not usd or not all(v.is_finite() for v in usd) or min(usd)<t.value+max(fee,Decimal("5")):
            raise Problem("可核实的美元现金不足或余额不可用。请在 TWS 内复核。")


def check_preview(preview):
    if (preview is None or preview.whatIfErrorCode or preview.whatIfErrorString or
         preview.rejectReason or preview.warningText or
         preview.status in ("Inactive","Cancelled","ApiCancelled","Rejected")):
        raise Problem("IBKR 预检返回警告或拒绝，未提交。请在 TWS 核实限价与权限。")
    raw = preview.commissionAndFees
    if raw is None:
        raw=preview.maxCommission
    try:
        fee=Decimal(str(raw))
    except InvalidOperation:
        raise Problem("未得到可核验的费用估算。") from None
    if preview.commissionCurrency!="USD" or not fee.is_finite() or not 0<=fee<1000000:
        raise Problem("券商费用估算无效，请改用 TWS 人工复核。")
    return fee


async def preflight(ib,t,account,contract):
    verify_window(t)
    if not ib.isConnected() or verify_account(ib.managedAccounts(),t.mode)!=account:
        raise Problem("连接或账户发生改变。")
    details=await asyncio.wait_for(ib.reqContractDetailsAsync(contract),10)
    verify_contract(details,t)
    orders=await asyncio.wait_for(ib.reqAllOpenOrdersAsync(),10)
    positions=await asyncio.wait_for(ib.reqPositionsAsync(),10)
    values=await asyncio.wait_for(ib.accountSummaryAsync(account),10)
    verify_funds(t,account,orders,positions,values,Decimal("0"))
    probe=make_order(t,account)
    probe.whatIf=True
    response=await asyncio.wait_for(ib.whatIfOrderAsync(contract,probe),15)
    fee=check_preview(response)
    verify_funds(t,account,orders,positions,values,fee)
    return fee


async def review(ib,t,ask):
    verify_window(t)
    account=verify_account(ib.managedAccounts(),t.mode)
    contract=contract_for(t)
    fee=await preflight(ib,t,account,contract)
    print("\n"+("【实盘 · 将动用真实资金】" if t.mode=="LIVE" else "【仅 IBKR 模拟账户】"))
    print("账户尾号",account[-4:],"  上市地",t.venue,"  合约",t.conid)
    print(t.description())
    print("限价名义金额 USD",t.value,"  IBKR 预估费用 USD",fee)
    print("本单不附带止盈止损。成交和撤销请到 TWS 核对。")
    challenge=f"{t.mode} {t.action} {t.symbol} {t.qty} {t.price} {account[-4:]} {t.ref}"
    started=time.monotonic()
    typed=await asyncio.to_thread(ask,"60 秒内逐字输入以下内容确认发送，直接回车退出\n"+challenge+"\n> ")
    if typed!=challenge or time.monotonic()-started>=60:
        raise Problem("未确认或已超时。")
    if not ib.isConnected() or verify_account(ib.managedAccounts(),t.mode)!=account:
        raise Problem("确认后连接或账户发生改变。")
    # Get a fresh snapshot after the human confirmation. Never replay on reconnect.
    orders=await asyncio.wait_for(ib.reqAllOpenOrdersAsync(),10)
    positions=await asyncio.wait_for(ib.reqPositionsAsync(),10)
    values=await asyncio.wait_for(ib.accountSummaryAsync(account),10)
    verify_funds(t,account,orders,positions,values,fee)
    verify_window(t)
    if time.monotonic()-started>=60 or not ib.isConnected():
        raise Problem("确认过期或连接已断开。")
    order=make_order(t,account)
    tickets.consume(t)
    print("正在向 TWS 发送一次。状态不明时不要重试。")
    try:
        trade=ib.placeOrder(contract,order)
        until=time.monotonic()+12
        while trade.orderStatus.status in ("","PendingSubmit","ApiPending") and time.monotonic()<until:
            await asyncio.sleep(.25)
        state=trade.orderStatus.status
        if state not in ("PreSubmitted","Submitted","Filled","Inactive","ApiCancelled","Cancelled"):
            raise RuntimeError()
        print("TWS 委托号",trade.order.orderId,"状态",state,"已成交股数",trade.orderStatus.filled)
        print("请到 TWS 的委托和成交记录确认最终结果。")
        return state
    except Exception:
        print("委托状态未知！请在 TWS 中查找订单标识",order.orderRef,"，不要重发。")
        return "Unknown"


async def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty() or len(sys.argv)!=1:
        raise Problem("请从独立的本机交互窗口启动。")
    t=tickets.read(input("请输入工作台中的 12 位订单复核码，回车退出 > ").strip().upper())
    print("待复核",t.description())
    verify_window(t)
    ib=IB()
    ib.RaiseRequestErrors=True
    try:
        await ib.connectAsync("127.0.0.1",PORT[t.mode],clientId=8781,timeout=5,
                              readonly=True,fetchFields=StartupFetch(0))
        await review(ib,t,input)
    finally:
        ib.disconnect()


if __name__=="__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except Problem as e:
        print(e)
    except (Exception,KeyboardInterrupt):
        print("流程中止。若已确认发送，请在 TWS 查看委托状态，不要重复提交。")
