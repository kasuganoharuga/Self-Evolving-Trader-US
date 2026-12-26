"""Read-only candidate search and a single, tool-free, anonymous Claude comparison."""
from itertools import zip_longest
import json
import time
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field
from . import ibkr, market as m, research
from .market import Problem

CACHE=m.LOCAL/"ai_quotes"
BACKUP=("AAPL","MSFT","AMD","NVDA","GOOGL","AMZN","META","JPM","WMT","COST","XOM","V","NFLX","KO","DIS","CSCO")


def fresh(doc,now):
    return (doc["source"]!="TWS Demo" and doc["received"]<=now+5 and
            m.bars(doc,"30m")[-1]["time"]==m.last_due(now) and
            m.bars(doc,"1d")[-1]["end"]>=m.clock(now-m.BUFFER)["last"])


def cached(sym,now):
    for path in (m.LOCAL/(sym+".json"),CACHE/(sym+".json")):
        if not path.exists():
            continue
        try:
            doc=json.loads(path.read_text(encoding="utf-8"))
            if doc["symbol"]==sym and doc["venue"] in ibkr.VENUES and fresh(doc,now):
                return doc
        except (OSError,ValueError,KeyError,TypeError,Problem):
            continue
    return None


def collect(required,watched,cfg,scan,valid,progress,*,live=False):
    """Use a dedicated read-only TWS client. Never modify the user's watchlist."""
    if not live and not ibkr.login.connected():
        raise Problem("等待本机 TWS 行情连接。")
    CACHE.mkdir(exist_ok=True)
    docs,skipped={},[]
    sources=[]
    names=list(required)
    with ibkr.connect(7496 if live else None,scanner=True,session_scan=live) as reader:
        if scan:
            pools=[]
            if cfg.universe!="watch":
                for code in ("MOST_ACTIVE","HOT_BY_VOLUME"):
                    if not valid():
                        raise Problem("本轮已停止。")
                    try:
                        hits=reader.scan(code,cfg.minPrice)
                    except Exception:
                        hits=[]
                    if hits:
                        pools.append(hits)
                        sources.append(("活跃成交" if code=="MOST_ACTIVE" else "相对放量")+f" {len(hits)}")
                if not pools:
                    pools.append(BACKUP)
                    sources.append("扫描不可用，使用内置备选")
            if cfg.universe!="market":
                pools.append(watched)
                sources.append("自选股")
            names.extend(s for row in zip_longest(*pools) for s in row if s)
        names=list(dict.fromkeys(names))
        n=0
        for sym in names:
            if len(docs)>=(max(len(required),cfg.pool) if scan else len(required)) or n>=cfg.pool+4:
                break
            if not valid():
                raise Problem("本轮已停止。")
            n+=1
            progress(f"核对行情 · {sym} · 已取得 {len(docs)} 个品种")
            try:
                sym=m.symbol(sym)
                doc=None if live else cached(sym,time.time())
                if not doc:
                    contract=reader.contract(sym)
                    doc=reader.download(contract)
                    if not fresh(doc,time.time()):
                        raise Problem("行情未到齐。")
                    if live and doc.get("historyDelayed"):
                        raise Problem("实盘 AI 缺少无延迟的历史行情权限。")
                    if not live:
                        m.save(CACHE/(sym+".json"),doc)
                    time.sleep(.4)
                if sym in required and doc["conid"]!=required[sym]:
                    raise Problem("合约变化。")
                docs[sym]=doc
            except Exception:
                skipped.append(sym)
                if len(skipped)>=4 and all(k in docs or k in skipped for k in required):
                    break
    return docs,sources,skipped


def features(doc,intraday_offset=0,daily_offset=0):
    intraday=m.analyze(doc,"30m",intraday_offset)
    daily=m.analyze(doc,"1d",daily_offset)
    def ratios(a):
        s=a["signal"]
        return [a["bias"],round(a["rsi"],1),s["距EMA20的ATR倍数"],s["均线五根斜率ATR"],
                s["区间百分位"],s["每分钟量相对前20根均值"],round(a["atr"]/a["price"]*100,2),
                "".join(s["最近五根收盘方向"]),s["提前收市日"]]
    s=intraday["signal"]
    structure=dict(ema_cross_20=s["近20根穿越均线次数"],overlap_5=s["近五根重叠度"])
    return dict(symbol=doc["symbol"],conid=doc["conid"],asof=intraday["asof"],structure=structure,
                price=intraday["price"],atr=intraday["atr"],signal=[ratios(intraday),ratios(daily)])


class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,str_strip_whitespace=True)


class View(Strict):
    id: int
    action: Literal["BUY","EXIT","WATCH"]
    reason: str = Field(min_length=1,max_length=300)


class Report(Strict):
    summary: str = Field(min_length=1,max_length=500)
    picks: list[View] = Field(max_length=12)


PROMPT="""这是一个使用延迟收盘数据的独立虚拟交易实验，不涉及真实资金。你负责在匿名候选之间比较技术形态。
每行第一项是候选编号，第二项是30分钟指标，第三项是日线指标。两组指标顺序均为：
趋势、RSI14、收盘距EMA20的ATR倍数、EMA五根斜率除以ATR、近20根区间百分位、相对每分钟量、ATR占价格百分比、最近五根收盘方向（旧到新）、是否提前收市日。
仅考虑做多。选出至多五个值得记录的标的，按信号强度排序。对趋势一致、量价配合且回撤风险可控的标的可用 BUY 表示愿意在下一完整半小时按参考收盘价限价试买，最多两个。明显走弱用 EXIT 表示如已持有则退出。其余用 WATCH 等待。没有机会允许全部观望。考虑延迟、开盘跳空、提前收市日和过度延伸。禁止杜撰新闻、名称、行情或保证收益。
summary 用简体中文简述整体判断与风险，100字内。reason 为每个选择用两个具体指标说明观察理由和一个失效条件，80字内。不传数量、价格、代码或订单。编号不能重复。"""


def schema(size):
    return {"type":"object","additionalProperties":False,"required":["summary","picks"],
            "properties":{"summary":{"type":"string"},"picks":{"type":"array","items":{
                "type":"object","additionalProperties":False,"required":["id","action","reason"],
                "properties":{"id":{"type":"integer","enum":list(range(1,size+1))},
                    "action":{"type":"string","enum":["BUY","EXIT","WATCH"]},"reason":{"type":"string"}}}}}}


def evaluate(items,model,closed,*,live=False,focus=()):
    key=research.key()
    if model not in research.MODELS or not key or not items:
        raise Problem("请检查 Claude 模型、密钥和可用候选。")
    # Local symbols, prices, positions, the IBKR account and budget stay off the wire.
    rows=[[j,*item["signal"]] for j,item in enumerate(items,1)]
    cfg={"format":{"type":"json_schema","schema":schema(len(items))}}
    if "-5-" in model:
        cfg["effort"]="medium"
    system=PROMPT
    if live:
        system=("这些匿名分类将用于用户本次明确授权的实盘美股限价交易。你不能访问账户或直接发单。"
                "只评价技术趋势。冲突、证据不足或风险过高时观察。最多一个BUY，EXIT只表达下行信号。"
                +PROMPT[PROMPT.index("每行第一项"):].replace("最多两个","最多一个").replace("愿意在下一完整半小时按参考收盘价限价试买","上行条件成立"))
    body={"当前休市":closed,"候选":rows}
    if live and focus:
        system=system.replace("选出至多五个","选出至多十二个")
        system+="优先复核列表中的每个编号必须单独返回一次。明确走弱用 EXIT，否则 WATCH。不能为这些编号给出 BUY。"
        body["优先复核"]=list(focus)
    elif not live:
        cases=[[i,x["cases"]] for i,x in enumerate(items,1) if x.get("cases")]
        if cases:
            system+="参考相似历史案例（候选编号、案例列表）。每例为来源、相似度、标准化盈亏R、退出标签、短线RSI及距EMA倍数。注意筛选偏差、亏损反例及样本不足，不将精选案例比例当胜率。"
            body["历史模拟案例"]=cases
    payload={"model":model,"max_tokens":4096,"system":system,"output_config":cfg,
             "messages":[{"role":"user","content":json.dumps(body,ensure_ascii=False)}]}
    try:
        with httpx.Client(timeout=100,trust_env=False,follow_redirects=False) as client:
            res=client.post("https://api.anthropic.com/v1/messages",json=payload,
                headers={"x-api-key":key,"anthropic-version":"2023-06-01"})
        if res.status_code!=200:
            raise Problem(f"Claude 返回 {res.status_code}，本轮停止，未自动重试。")
        data=res.json()
        if data["stop_reason"]!="end_turn":
            raise Problem("模型未正常结束，未采用结果。")
        content="".join(b["text"] for b in data["content"] if b["type"]=="text")
        report=Report.model_validate_json(content)
        ids=[v.id for v in report.picks]
        if (len(ids)!=len(set(ids)) or any(not 1<=j<=len(items) for j in ids)
                or not set(focus).issubset(ids) or any(v.id in focus and v.action=="BUY" for v in report.picks)
                or sum(v.action=="BUY" for v in report.picks)>(1 if live else 2)):
            raise ValueError()
        usage=data.get("usage",{})
        tokens=[int(usage.get(k,0)) for k in ("input_tokens","output_tokens")]
        return report,tokens
    except httpx.HTTPError:
        raise Problem("Claude 请求中断，本轮未采用，未重试。") from None
    except (ValueError,TypeError,KeyError,AttributeError):
        raise Problem("模型结果格式异常，已拒绝本轮全部信号。") from None
