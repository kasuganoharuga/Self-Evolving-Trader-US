"""Loopback-only US desk. Run python -m usdesk.server from the project root."""
import json
import secrets
import threading
import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import market as m, paper, ibkr, research, tickets, schedules, robot
from .autopilot import engine
from . import live_limits, journal, performance
from .market import LOCAL, ROOT, Problem

GUARD = threading.RLock()
TOKEN = secrets.token_urlsafe(32)
WATCH = LOCAL / "symbols.list"
DEFAULT = ["AAPL","NVDA","MSFT","SPY"]
last_request = {}
status = {}


def watched():
    if WATCH.exists():
        return json.loads(WATCH.read_text(encoding="utf-8"))
    return [sym for sym in DEFAULT if (LOCAL/(sym+".json")).exists()]


def sync(sym):
    with GUARD:
        generation = ibkr.login.generation
        names = watched()
        if sym not in names and len(names)>=12:
            raise Problem("自选最多 12 个品种，请先移除一项。")
        if time.monotonic() < last_request.get(sym,0):
            raise Problem("该股票刚刷新过，请稍等 30 秒。")
        prev = m.load(sym) if sym in names else None
        last_request[sym] = time.monotonic()+30
    with ibkr.connect() as session:
        contract = session.contract(sym) if not prev else {k:prev[k] for k in ["symbol","conid","name","venue"]}
        doc = session.download(contract)
    with GUARD:
        if generation != ibkr.login.generation:
            raise Problem("行情连接已切换，已忽略原连接的返回数据。")
        return store_doc(sym, doc, prev)


def store_doc(sym,doc,prev):
    with GUARD:
        if doc.get("source")=="TWS Demo":
            raise Problem("当前为 Demo 演示环境，已隔离演示 K 线，保留已有行情。")
        names = watched()
        if prev and sym not in names:
            raise Problem("该品种已移除。")
        if sym in names:
            prev=m.load(sym)
        if prev and (prev["conid"] != doc["conid"] or prev["received"] > doc["received"]):
            raise Problem("新快照合约不符或时间早于本地记录。")
        if prev and any(m.bars(doc,t)[-1]["end"]<m.bars(prev,t)[-1]["end"] for t in ("1d","30m")):
            raise Problem("行情时间倒退，保留原有记录。")
        if sym not in names and len(names)>=12:
            raise Problem("自选品种已满。")
        m.save(LOCAL / (sym+".json"),doc)
        if sym not in names:
            m.save(WATCH,names+[sym])
        settle(doc)
        status.pop(sym,None)
    return {"symbol":sym}


def settle(doc):
    b = paper.book()
    if any(o["symbol"]==doc["symbol"] for o in b["orders"]):
        paper.match(b,doc["symbol"],m.series(doc,"30m"))
        paper.commit(b)


def instruments():
    with GUARD:
        return {s:m.load(s)["conid"] for s in watched()}


def monitor(stop):
    # Always fetch after the first verified TWS handshake, even on holidays.
    seen = set()
    while not stop.wait(5):
        if not ibkr.login.connected():
            continue
        for s in watched():
            if stop.is_set() or not ibkr.login.connected():
                break
            try:
                with GUARD:
                    doc = m.load(s)
                    key = (ibkr.login.generation,s,doc["conid"])
                    now = time.time()
                    fresh = (m.bars(doc,"30m")[-1]["time"]>=m.last_due(now) and
                             m.bars(doc,"1d")[-1]["end"]>=m.clock(now-m.BUFFER)["last"])
                    if (key in seen and fresh) or time.monotonic() < last_request.get(s,0):
                        continue
                sync(s)
                seen.add(key)
                last_request[s] = time.monotonic()+60
            except Problem as exc:
                with GUARD:
                    status[s] = str(exc)
                    last_request[s] = time.monotonic()+180
            except Exception:
                with GUARD:
                    status[s] = "自动更新失败，请检查 TWS 或手动刷新。"
                    last_request[s] = time.monotonic()+180
            if stop.wait(3):
                break


@asynccontextmanager
async def lifespan(app):
    with GUARD:
        for sym in watched():
            settle(m.load(sym))
    stop = threading.Event()
    ibkr.login.restore()
    threading.Thread(target=ibkr.stream_worker,args=(stop,instruments),daemon=True).start()
    threading.Thread(target=monitor,args=(stop,),daemon=True).start()
    threading.Thread(target=engine.worker,args=(stop,watched),daemon=True).start()
    threading.Thread(target=performance.worker,args=(engine,stop),daemon=True).start()
    yield
    stop.set()
    engine.invalidate()
    ibkr.login.forget()


app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)


def error(msg,code=400):
    return JSONResponse({"error":msg},status_code=code)


@app.middleware("http")
async def private(request:Request, call_next):
    if request.headers.get("host") != "127.0.0.1:8778":
        return error("仅限本机。",403)
    if request.method not in ("GET","HEAD"):
        if (request.headers.get("origin")!=ibkr.ORIGIN
                or not secrets.compare_digest(request.headers.get("x-desk-key","").encode(),TOKEN.encode())):
            return error("请重新打开本机页面。",403)
    try:
        res = await call_next(request)
    except Exception:
        res = error("本次操作失败。请检查连接状态、数据格式及本地目录。",500)
    res.headers.update({"Cache-Control":"no-store","Referrer-Policy":"no-referrer",
        "X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})
    return res


@app.exception_handler(Problem)
async def problem(req,exc):
    return error(str(exc))


@app.exception_handler(RequestValidationError)
async def invalid(req,exc):
    return error("请检查股票代码、数量、价格和周期。")


@app.get("/")
def home():
    return FileResponse(ROOT/"static"/"index.html")


@app.get("/charts.js")
def charts():
    return FileResponse(ROOT.parent/"web"/"static"/"vendor"/"lightweight-charts.js",media_type="application/javascript")


@app.get("/api/state")
def state():
    with GUARD:
        now = int(time.time())
        entries = []
        for s in watched():
            d = m.load(s)
            rows = m.bars(d,"30m")
            days = m.bars(d,"1d")
            r = rows[-1]
            eod = days[-1]["end"]>=r["end"]
            price = days[-1]["close"] if eod else r["close"]
            prev = days[-2 if eod else -1]["close"]
            entries.append(dict(symbol=s, venue=d["venue"],name=d["name"],conid=d["conid"],
                               received=d["received"], source=d.get("source","IBKR 插件"), historyDelayed=d.get("historyDelayed",False),
                               price=price,change=100*(price/prev-1),
                               end=max(days[-1]["end"],r["end"]), paper_ref=r["close"],
                               spark=[day["close"] for day in days[-24:]],
                               stale=r["time"]<m.last_due(now), issue=status.get(s),quote=ibkr.login.quotes.get(s)))
        ledger = paper.portfolio({e["symbol"]:e["price"] for e in entries})
        return dict(key=TOKEN, version="US 1.2", feed=ibkr.login.message, connected=ibkr.login.connected(), port=ibkr.login.port, clock=m.clock(now),
                    claude=bool(research.key()), model=engine.note_model(), stocks=entries, account=ledger,
                    live=live_limits.info())


def chart_data(sym,tf):
    if tf not in m.TF or sym not in watched():
        raise Problem("请先添加这个美股品种。")
    return m.analyze(m.load(sym),tf)


@app.get("/api/chart/{sym}/{tf}")
def chart(sym:str,tf:str):
    sym = m.symbol(sym)
    a = chart_data(sym,tf)
    a["note"] = research.read_note(sym,tf,a,engine.note_model())
    return a


@app.post("/api/analysis/{sym}/{tf}")
def analysis(sym:str,tf:str):
    sym = m.symbol(sym)
    a = chart_data(sym,tf)
    return research.discuss(sym,tf,a,engine.note_model())


@app.get("/api/ai-sim")
def ai_state():
    return dict(**engine.state(),live=live_limits.info())


@app.get("/api/performance")
def performance_summary(account:str="sim",period:str="all"):
    with engine.lock:
        snapshot=engine.data()
    return performance.page(snapshot,account,period)


@app.get("/api/journal")
def learning_journal(section:str="decisions",symbol:str="",mode:str="all",start:str="",end:str="",number:int=1):
    with GUARD:
        manual=paper.book()
    with engine.lock:
        # The engine commits changes by replacing the snapshot, never mutating it in place.
        snapshot=engine.data()
    return journal.page(snapshot,manual,engine.path.parent,section,symbol,mode,start,end,number)


@app.post("/api/ai-sim/settings")
def ai_settings(cfg:robot.Settings):
    if set(cfg.model_fields_set)!=set(robot.Settings.model_fields):
        raise Problem("请提交全部设置，检查数值及模型。")
    engine.settings(cfg)
    return ai_state()


class SimCommand(BaseModel):
    model_config={"extra":"forbid","strict":True}
    confirm: bool


@app.post("/api/ai-sim/{action}")
def ai_control(action:str,req:SimCommand):
    if not req.confirm:
        raise Problem("未确认操作。")
    if action=="practice":
        engine.practice(watched,force=True)
    elif action=="review":
        engine.retrospective()
    else:
        engine.control(action)
    return ai_state()


@app.post("/api/live/budget")
def live_budget(req:live_limits.Budget):
    live_limits.configure(req)
    return ai_state()


@app.post("/api/live/lock")
def live_lock(req:SimCommand):
    if not req.confirm:
        raise Problem("请确认锁定。")
    live_limits.lock()
    return ai_state()


@app.post("/api/refresh/{sym}")
def refresh(sym:str):
    return sync(m.symbol(sym))


@app.post("/api/remove/{sym}")
def remove(sym:str):
    with GUARD:
        sym = m.symbol(sym)
        names = watched()
        b = paper.book()
        if sym in b["positions"] or any(o["symbol"]==sym for o in b["orders"]):
            raise Problem("该股票还有持仓或挂单，不能移除。")
        if len(names)<=1 or sym not in names:
            raise Problem("请保留至少一个品种。")
        m.save(WATCH,[s for s in names if s!=sym])
    return {"ok":True}


@app.post("/api/paper/place")
def place(req:paper.Ticket):
    with GUARD:
        s=m.symbol(req.symbol)
        if s not in watched():
            raise Problem("请选择已添加的品种。")
        paper.submit(m.load(s),req,time.time())
    return {"ok":True}


@app.post("/api/paper/cancel/{oid}")
def cancel(oid:int):
    with GUARD:
        b=paper.book()
        paper.cancel(b,oid)
        paper.commit(b)
    return {"ok":True}


class Replay(BaseModel):
    count:int = Field(ge=1,le=120)
    qty:int = Field(ge=1,le=100000)
    stop_atr:float = Field(ge=.5,le=5)
    reward:float = Field(ge=.5,le=6)


@app.post("/api/replay/{sym}/{tf}")
def replay(sym:str,tf:str,req:Replay):
    return paper.replay(m.load(m.symbol(sym)),tf,**req.model_dump())


@app.post("/api/ticket/{method}")
def prepare_ticket(method:str,req:tickets.Draft):
    with GUARD:
        if req.symbol not in watched() or method not in ("basket","review","immediate"):
            raise Problem("请选择自选列表内的美股和复核方式。")
        doc=m.load(req.symbol)
        if method=="immediate":
            return schedules.immediate(req,doc)
        if method=="basket":
            if req.mode=="LIVE":
                live_limits.check_amount(req,live_limits.info()["cap"])
            return tickets.basket(req,doc)
        return tickets.prepare(req,doc)


@app.get("/api/schedules")
def schedule_board():
    return {"sessions":schedules.sessions(time.time()),"plans":schedules.recent()}


@app.post("/api/schedules/draft")
def schedule_draft(req:schedules.Request):
    with GUARD:
        if req.symbol not in watched():
            raise Problem("请先将股票加入自选股。")
        return schedules.prepare(req,m.load(req.symbol))


@app.post("/api/schedules/discard/{ref}")
def schedule_discard(ref:str):
    return schedules.discard(ref)


@app.post("/api/ibkr/disconnect")
def disconnect():
    with GUARD:
        ibkr.login.forget(persist=True)
        status.clear()
    return {"ok":True}


@app.post("/api/ibkr/auto/{port}")
def auto(port:int):
    with GUARD:
        ibkr.login.enable(port)
    return {"ok":True}


@app.post("/api/ibkr/test/{sym}/{port}")
def probe(sym:str,port:int):
    sym = m.symbol(sym)
    with ibkr.connect(port) as session:
        data = session.contract(sym)
        doc = session.download(data)
        last = m.bars(doc,"30m")[-1]
        store_doc(sym, doc, m.load(sym) if sym in watched() else None)
        ibkr.login.enable(port)
        last_request[sym] = time.monotonic()+60
        return dict(**data,price=last["close"],end=last["end"],port=port)


@app.post("/api/ibkr/import")
def plugin_snapshot(raw:dict):
    doc = ibkr.valid_snapshot(raw)
    sym = doc["symbol"]
    with GUARD:
        return store_doc(sym, doc, m.load(sym) if sym in watched() else None)


app.mount("/static",StaticFiles(directory=ROOT/"static"),name="static")

if __name__=="__main__":
    uvicorn.run(app,host="127.0.0.1",port=8778,access_log=False,log_level="warning",proxy_headers=False)
