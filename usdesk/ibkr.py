"""Read US stock bars through local TWS. This module never places orders."""
import asyncio
import logging
import re
import math
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from ib_async import IB, RequestError, StartupFetch, Stock, Index, ScannerSubscription
from decimal import Decimal

from .market import Problem, check, DAYS, LOCAL, save, symbol, clock, et

ORIGIN = "http://127.0.0.1:8778"
PORTS = {7497:"TWS Paper",4002:"IB Gateway Paper",7496:"TWS Live 只读"}
VENUES = {"NYSE","NASDAQ","ARCA","AMEX","BATS","NYSEARCA","ISLAND","IEX","EDGEA","NYSE AMERICAN","NYSEAMERICAN"}
# Never log session identifiers or raw broker responses.
logging.getLogger("ib_async").setLevel(logging.CRITICAL)


class Switch:
    """Persist only the market data port. Never persist account information."""
    def __init__(self):
        self.port = None
        self.active = False
        self.message = "未启用 TWS 行情自动更新"
        self.quotes = {}
        self.generation = 0
        self.path = LOCAL/"paper-feed.port"

    def restore(self):
        if self.path.exists():
            value = self.path.read_text(encoding="utf-8").strip()
            if value in {str(p) for p in PORTS}:
                self.enable(int(value),persist=False)

    def enable(self,port,persist=True):
        if port not in PORTS:
            raise Problem("请选择允许的行情端口。")
        if persist:
            save(self.path,port)
        if port!=self.port:
            self.generation += 1
            self.port=port
            self.invalidate("等待连接本机 "+PORTS[port])

    def invalidate(self,msg):
        self.active=False
        self.quotes={}
        self.message=msg

    def connected(self):
        return self.active and self.port in PORTS

    def forget(self,persist=False):
        if persist:
            save(self.path,0)
        self.port = None
        self.generation += 1
        self.invalidate("未启用 TWS 行情自动更新")


login = Switch()
wire = threading.Lock()


def normalize(rows, tf):
    raw = {k:[] for k in ("time","open","high","low","close","volume")}
    for row in rows:
        if tf=="1d":
            d = row.date.date() if isinstance(row.date,datetime) else row.date
            if d not in DAYS:
                continue
            t = DAYS[d][0]
        else:
            if not isinstance(row.date, datetime) or row.date.tzinfo is None:
                raise Problem("IBKR 分钟线缺少时区。")
            t = int(row.date.timestamp())
        raw["time"].append(t)
        for k in ("open","high","low","close","volume"):
            raw[k].append(float(getattr(row,k)))
    return raw


def valid_snapshot(raw):
    """Validate personal connector exports and retain only regular-session OHLCV."""
    try:
        s = symbol(raw["symbol"])
        received = int(raw["received"])
        if received > time.time()+5 or raw["venue"] not in VENUES or int(raw["conid"])<=0:
            raise Problem("快照的市场、合约或获取时间无效。")
        bars = {}
        for tf in ("1d","30m"):
            data=raw["bars"][tf]
            bars[tf]={k:data[k] for k in ("time","open","high","low","close","volume","delayed") if k in data}
        doc=dict(symbol=s,received=received,bars=bars,source="IBKR 插件",venue=raw["venue"],
                 conid=int(raw["conid"]),name=str(raw["name"])[:120])
        check(doc)
        return doc
    except (ValueError,KeyError,AttributeError,TypeError,OverflowError):
        raise Problem("IBKR 行情格式无效。") from None


class Reader:
    def __init__(self, loop, broker):
        self.loop, self._broker = loop, broker
        self.history_delayed = False

    def _message(self, req_id, code, *unused):
        if code==2188:
            self.history_delayed=True

    def start(self, port, client_id=8778):
        if port not in PORTS:
            raise Problem("仅支持指定的本机行情端口。")
        ib = self._broker
        ib.RaiseRequestErrors = True
        self.loop.run_until_complete(ib.connectAsync("127.0.0.1",port,clientId=client_id,
                  timeout=5,readonly=True,fetchFields=StartupFetch(0)))
        # Check the account type from the handshake without loading or exporting the account.
        ids = ib.managedAccounts()
        pattern=r"U[0-9]+" if port==7496 else r"DU[0-9]+"
        if len(ids)!=1 or not re.fullmatch(pattern,ids[0]):
            raise Problem("TWS 账户类型与行情端口不匹配或存在多个账号，已断开。")
        if not int(ids[0].lstrip("DU")):
            raise Problem("当前为 Demo 演示环境，已断开。请切换到个人 Paper 账户。")
        self.source=PORTS[port]
        ib.errorEvent.connect(self._message)
        ib.reqMarketDataType(3)

    async def _identify(self,sym):
        results = await asyncio.wait_for(self._broker.reqContractDetailsAsync(
            Stock(sym.replace("."," "),"SMART","USD")),timeout=15)
        hits = [d for d in results if d.contract.secType=="STK" and d.contract.currency=="USD"
                and d.contract.primaryExchange in VENUES and d.contract.symbol.replace(" ",".")==sym]
        if len(hits)!=1:
            raise Problem("未找到唯一的美股或 ETF，请核对代码。")
        c=hits[0].contract
        return dict(symbol=sym, name=hits[0].longName or sym, conid=int(c.conId),venue=c.primaryExchange)

    def contract(self,sym):
        return self.loop.run_until_complete(self._identify(symbol(sym)))

    def scan(self,code,minimum):
        if code not in ("MOST_ACTIVE","HOT_BY_VOLUME"):
            raise Problem("不支持该扫描类型。")
        req=ScannerSubscription(numberOfRows=25,instrument="STK",locationCode="STK.US.MAJOR",
                scanCode=code,abovePrice=Decimal(str(minimum)),stockTypeFilter="CORP")
        rows=self.loop.run_until_complete(asyncio.wait_for(self._broker.reqScannerDataAsync(req),12))
        names=[]
        for item in rows:
            c=item.contractDetails.contract
            if c.secType!="STK" or c.currency!="USD" or c.primaryExchange not in VENUES:
                continue
            try:
                names.append(symbol(c.symbol))
            except Problem:
                continue
        return list(dict.fromkeys(names))

    def daily_closes(self,sym,conid=None):
        # The index is never a trade candidate. No subscriptions or snapshots.
        if sym=="@SPX":
            instrument=Index("SPX","CBOE","USD")
        else:
            stock_id=conid or self.contract(symbol(sym))["conid"]
            instrument=Stock(symbol(sym).replace("."," "),"SMART","USD",conId=stock_id)
        rows=self.loop.run_until_complete(self._broker.reqHistoricalDataAsync(
            instrument,endDateTime="",durationStr="2 Y",barSizeSetting="1 day",
            whatToShow="TRADES",useRTH=True,formatDate=2,keepUpToDate=False,timeout=15))
        if not rows:
            raise Problem("未收到可用的日线收盘价。")
        return normalize(rows,"1d")

    def download(self,contract):
        tick=Stock(contract["symbol"].replace("."," "),"SMART","USD",conId=contract["conid"])
        received=int(time.time())
        bars={}
        for tf,duration,size in [("1d","2 Y","1 day"),("30m","1 M","30 mins")]:
            data=self.loop.run_until_complete(self._broker.reqHistoricalDataAsync(
                tick,endDateTime="",durationStr=duration,barSizeSetting=size,whatToShow="TRADES",
                useRTH=True,formatDate=2,keepUpToDate=False,timeout=30))
            if not data:
                raise Problem("IBKR 未返回历史行情，请检查行情和 API 权限。")
            bars[tf]=normalize(data,tf)
        doc=dict(**contract,received=received,bars=bars,source=self.source,historyDelayed=self.history_delayed)
        check(doc)
        return doc


@contextmanager
def connect(port=None, *, stream=False, scanner=False, session_scan=False):
    port = login.port if port is None else port
    if port not in PORTS:
        raise Problem("请先测试本机 IBKR 行情连接，或通过现有 ChatGPT 插件更新。")
    exclusive=not stream and not scanner
    if exclusive and not wire.acquire(blocking=False):
        raise Problem("正在读取 IBKR，请等待当前请求完成。")
    loop=asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    broker=None
    client_id=(8785 if session_scan else 8780) if scanner else 8779 if stream else 8778
    try:
        broker=IB()
        reader=Reader(loop,broker)
        reader.start(port,client_id)
        yield reader
    except RequestError as e:
        raise Problem(f"IBKR 读取出错（{e.code}），请检查合约、行情订阅和访问频率。") from None
    except (OSError,TimeoutError,ConnectionError):
        raise Problem(f"未连通本机 {PORTS[port]}（{port}）。请检查 Socket、只读设置及客户端 ID {client_id}。") from None
    finally:
        try:
            if broker:
                broker.disconnect()
            loop.run_until_complete(asyncio.sleep(0))
        finally:
            loop.close()
            asyncio.set_event_loop(None)
            if exclusive:
                wire.release()


def quote(t):
    price = t.last
    if not isinstance(price,(int,float)) or not math.isfinite(price) or price<=0:
        return None
    kind = getattr(t.marketDataType, "value", t.marketDataType)
    last_stamp = getattr(t,"delayedLastTimestamp" if kind in (3,4) else "lastTimestamp",None)
    return {"price":price, "kind":{1:"实时源",2:"冻结",3:"延迟",4:"延迟冻结"}.get(kind,"时效未知"),
            "tick":int(last_stamp.timestamp()) if isinstance(last_stamp,datetime) else None,
            "received":int(t.time.timestamp()) if t.time else None}


def minute_price(rows,now):
    """Display-only fallback. A following bar must prove the minute has ended."""
    if len(rows)<2:
        return None
    row,nxt=rows[-2:]
    if not isinstance(row.date,datetime) or row.date.tzinfo is None or not isinstance(nxt.date,datetime) or nxt.date.tzinfo is None:
        return None
    start,after=int(row.date.timestamp()),int(nxt.date.timestamp())
    session=DAYS.get(et(now).date())
    if (not session or not session[0]<=start<after<session[1] or
            start%60 or after<start+60 or after>now or not isinstance(row.close,(int,float)) or
            not math.isfinite(row.close) or row.close<=0):
        return None
    return dict(price=row.close,kind="延迟参考",minuteEnd=start+60,received=int(now),tick=None)


async def minute_reference(ib,stock):
    rows=await ib.reqHistoricalDataAsync(stock,endDateTime="",durationStr="1 D",barSizeSetting="1 min",
            whatToShow="TRADES",useRTH=True,formatDate=2,keepUpToDate=False,timeout=12)
    return minute_price(rows,time.time())


class Intraday:
    """One rate-limited fallback request at a time. Never feed a quote into the ledger."""
    def __init__(self):
        self.pending=None
        self.last={}
        self.refs={}
        self.next_try=0

    def update(self,ib,ticks,prices,now):
        if self.pending is not None and self.pending.done():
            if not self.pending.cancelled() and not self.pending.exception():
                ref=self.pending.result()
                if ref:
                    self.refs[self.key]=ref
            self.pending=None
        if not clock(now)["open"]:
            self.refs.clear()
            return
        candidates=[]
        for sym,(stk,_) in ticks.items():
            key=(sym,stk.conId)
            current=prices.get(sym)
            if current and now-(current["received"] or 0)<180 and current["kind"] not in ("冻结","延迟冻结"):
                continue
            ref=self.refs.get(key)
            if ref and 0<=now-ref["received"]<420 and (not current or (current["tick"] or 0)<ref["minuteEnd"]):
                prices[sym]=ref
            if self.pending is None and now>=self.next_try and now-self.last.get(key,0)>=90:
                candidates.append(key)
        if candidates:
            key=min(candidates,key=lambda item:self.last.get(item,0))
            self.key=key
            self.last[key]=now
            self.next_try=now+20
            self.pending=asyncio.create_task(minute_reference(ib,ticks[key[0]][0]))

    async def stop(self):
        if self.pending:
            self.pending.cancel()
            await asyncio.gather(self.pending,return_exceptions=True)


async def quotes_loop(reader,stop,instruments,generation):
    """Receive only regular watchlist data, no chargeable regulatory snapshots."""
    fallback=Intraday()
    try:
        await subscribe(reader,stop,instruments,generation,fallback)
    finally:
        await fallback.stop()


async def subscribe(reader,stop,instruments,generation,fallback):
    ib = reader._broker
    ticks = {}
    while not stop.is_set() and login.generation == generation and ib.isConnected():
        names=instruments()
        for sym in list(ticks):
            if names.get(sym) != ticks[sym][0].conId:
                ib.cancelMktData(ticks.pop(sym)[0])
        for sym,conid in names.items():
            if sym not in ticks:
                stk=Stock(sym.replace("."," "),"SMART","USD",conId=conid)
                ticks[sym]=(stk,ib.reqMktData(stk, snapshot=False, regulatorySnapshot=False))
        if login.generation != generation:
            break
        prices={s:info for s,(_,tick) in ticks.items() if (info:=quote(tick))}
        now=time.time()
        fallback.update(ib,ticks,prices,now)
        login.active=True
        login.quotes=prices
        label = PORTS[login.port]
        info=f"盘中参考 {len(prices)}/{len(names)}" if clock(now)["open"] else "常规时段休市"
        login.message=f"{label} 已连接 · {info}"
        await asyncio.sleep(1)


def stream_worker(stop,instruments):
    while not stop.is_set():
        port,gen = login.port,login.generation
        if not port:
            stop.wait(1)
            continue
        issue="连接中断，等待重连"
        try:
            with connect(port,stream=True) as reader:
                reader.loop.run_until_complete(quotes_loop(reader,stop,instruments,gen))
        except Problem as exc:
            issue=str(exc).replace("ID 8778","ID 8779")
        except Exception:
            issue="报价连接异常，请检查 TWS 端口和行情权限"
        if gen==login.generation:
            login.invalidate(issue)
            for _ in range(25):
                if stop.wait(1) or gen!=login.generation:
                    break
