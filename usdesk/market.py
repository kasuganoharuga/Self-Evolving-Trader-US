"""RTH only. Every bar has both its opening timestamp and its true close (ET calendar)."""
from bisect import bisect_right, bisect_left
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import math
import re
import time
import os

import exchange_calendars as xc
import pandas as pd
from sim.data import _ema, _atr
from sim.market_facts import compute_market_facts

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "local"
LOCAL.mkdir(exist_ok=True)
NY = ZoneInfo("America/New_York")
TF = ("30m", "1h", "4h", "1d", "1w")
CAL = xc.get_calendar("XNYS", start="2000-01-01", end=f"{datetime.now(NY).year+4}-12-31")
DAYS = {d.date(): (int(op.timestamp()), int(end.timestamp()))
        for d, op, end in CAL.schedule[["open", "close"]].itertuples()}
OPENS = [x[0] for x in DAYS.values()]
CLOSES = [x[1] for x in DAYS.values()]
SLOTS = [t for op, cl in DAYS.values() for t in range(op, cl, 1800)]
# IBKR bars can arrive with delayed last values. Never consume the building candle.
BUFFER = 20 * 60


class Problem(Exception):
    pass


def symbol(raw):
    s = raw.strip().upper()
    if not re.fullmatch(r"[A-Z]{1,6}(?:[. ][A-Z])?", s):
        raise Problem("请输入美股代码，例如 AAPL 或 BRK.B。")
    return s.replace(" ", ".")


def et(t):
    return datetime.fromtimestamp(t, NY)


def clock(now):
    i = bisect_right(OPENS, now) - 1
    opened = OPENS[i] <= now < CLOSES[i]
    return dict(open=opened, now=now, next=CLOSES[i] if opened else OPENS[i+1],
                last=CLOSES[bisect_right(CLOSES, now)-1], buffer=BUFFER//60)


def last_due(now):
    return SLOTS[bisect_right(SLOTS, now - BUFFER - 1800) - 1]


def next_slot(ts):
    return SLOTS[bisect_left(SLOTS, ts)]


def save(path, obj):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    os.replace(temp, path)


def load(sym):
    path = LOCAL / (symbol(sym) + ".json")
    if not path.is_file():
        raise Problem("还没有这个品种的历史记录。请连接 IBKR 后添加。")
    item = json.loads(path.read_text(encoding="utf-8"))
    if item["symbol"] != sym:
        raise Problem("本地品种与文件不匹配。")
    return item


def timestamp(value):
    if isinstance(value, (float, int)):
        return int(value / 1000 if value > 1e11 else value)
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not t.tzinfo:
        raise Problem("缺少 IBKR 行情时区。")
    return int(t.timestamp())


def bars(doc, tf):
    raw = doc["bars"][tf]
    keys = ["time", "open", "high", "low", "close", "volume"]
    if not raw.get("time") or any(len(raw.get(k, [])) != len(raw["time"]) for k in keys):
        raise Problem("IBKR 历史行情为空或列长度异常，请检查行情权限。")
    cutoff = doc["received"] - max(BUFFER, int(raw.get("delayed") or 0))
    rows = []
    for t, op, h, l, c, vol in zip(*(raw[k] for k in keys)):
        ts = timestamp(t)
        day = et(ts).date()
        if tf == "1d" and ts % 86400 == 0:
            day = datetime.fromtimestamp(ts, ZoneInfo("UTC")).date()
        if day not in DAYS:
            continue
        start, end = DAYS[day]
        if tf == "1d":
            ts = start
        elif ts < start or ts >= end or (ts - start) % 1800:
            continue
        else:
            end = ts + 1800
        if end > cutoff:
            continue
        if any(not isinstance(v, (float, int)) or not math.isfinite(v) or v <= 0 for v in [op,h,l,c]) or h < l:
            raise Problem("行情价格异常，已停止处理该品种。")
        adjusted = not (l <= min(op,c) <= max(op,c) <= h)
        if adjusted:
            if tf != "1d" or max(max(c,op)-h, l-min(c,op)) > c*0.005:
                raise Problem("行情高低价异常，停止处理。")
            h, l = max(h,c,op), min(l,c,op)
        if rows and ts <= rows[-1]["time"]:
            raise Problem("行情重复或乱序。")
        rows.append(dict(time=ts, end=end, open=op, high=h, low=l, close=c,
                         volume=max(0, int(vol or 0)), adjusted=adjusted))
    if not rows:
        raise Problem("未获得已收盘的常规交易时段行情。")
    return rows


def combine(rows):
    return dict(time=rows[0]["time"], end=rows[-1]["end"], open=rows[0]["open"],
                high=max(r["high"] for r in rows), low=min(r["low"] for r in rows),
                close=rows[-1]["close"], volume=sum(r["volume"] for r in rows),
                adjusted=any(r["adjusted"] for r in rows))


@lru_cache(maxsize=1000)
def week(day):
    monday = day - timedelta(days=day.weekday())
    return [DAYS[d] for i in range(5) if (d := monday + timedelta(days=i)) in DAYS]


def series(doc, tf):
    if tf not in TF:
        raise Problem("不支持该周期。")
    if tf in ("30m","1d"):
        return bars(doc, tf)
    groups = {}
    for row in bars(doc, "1d" if tf == "1w" else "30m"):
        day = et(row["time"]).date()
        if tf == "1w":
            sessions = week(day)
            key = (sessions[0][0], sessions[-1][1], len(sessions))
        else:
            op, cl = DAYS[day]
            step = 3600 if tf == "1h" else 14400
            start = op + ((row["time"] - op) // step) * step
            end = min(cl, start+step)
            key = (start, end, (end-start)//1800)
        groups.setdefault(key, []).append(row)
    return [combine(part) for (start,end,count),part in groups.items()
            if len(part) == count and part[0]["time"] == start and part[-1]["end"] == end]


def check(doc):
    for tf in ("1d","30m"):
        if len(series(doc,tf)) < 25:
            raise Problem("该品种有效历史不足 25 根，无法可靠计算指标。")


def frame(rows):
    f = pd.DataFrame(rows)
    if not f.empty:
        f["ema20"] = _ema(f.close, 20)
        f["atr"] = _atr(f, 14)
    return f


def analyze(doc, tf, offset=0):
    rows = series(doc, tf)
    if offset:
        rows = rows[:-offset]
    if len(rows) < 25:
        raise Problem("当前时间段历史不足，换一个周期或缩短回放。")
    last = rows[-1]
    higher = {"30m":"1h","1h":"4h","4h":"1d","1d":"1w"}.get(tf)
    ht = [r for r in series(doc,higher) if r["end"] <= last["end"]] if higher else []
    f = frame(rows)
    facts = compute_market_facts(f, frame(ht) if len(ht)>=20 else None)
    atr, c, ema = facts["atr"], last["close"], facts["ema20"]
    if not (atr>0 and ema>0):
        raise Problem("指标无效。")
    gains = f.close.diff().clip(lower=0).ewm(alpha=1/14, adjust=False).mean().iloc[-1]
    losses = (-f.close.diff()).clip(lower=0).ewm(alpha=1/14, adjust=False).mean().iloc[-1]
    rsi = float(100*gains/(gains+losses)) if gains+losses else 50
    slope = (ema-f.ema20.iloc[-6])/atr
    bias = "上行" if c>ema and slope>0.1 else "下行" if c<ema and slope<-.1 else "震荡"
    low, high = facts["low_20"], facts["high_20"]
    prev = rows[-2]["close"]
    # Short sessions, the closing half-hour and holiday weeks have different volumes.
    def minutes(r):
        if tf == "1w":
            return sum(end-start for start,end in week(et(r["time"]).date()))//60
        return (r["end"]-r["time"])//60
    duration = minutes(last)
    avg = sum(r["volume"] / minutes(r) for r in rows[-21:-1]) * duration / 20
    volume = float(last["volume"]/avg) if avg else None
    context = {"bull":"上行","bear":"下行","flat":"震荡"}.get(facts["htf_dir"]) if facts["htf_available"] else None
    # Fixed, dimensionless descriptors. Account, IBKR bars, prices and orders stay local.
    signal = dict(周期=tf, 近20根趋势=bias, 大周期=higher if context else None, 大周期趋势=context,
                  距EMA20的ATR倍数=round((c-ema)/atr,1), 均线五根斜率ATR=round(float(slope),1),
                  RSI14=round(rsi), 区间百分位=round(facts["pos_20_buy"]*100),
                  本根交易分钟=duration, 提前收市日=DAYS[et(last["time"]).date()][1]-DAYS[et(last["time"]).date()][0]<23400,
                  每分钟量相对前20根均值=round(volume,1) if volume is not None else None,
                  近20根穿越均线次数=facts["ema_cross_20"], 近五根重叠度=round(facts["overlap_5"],2),
                  最近五根收盘方向=["升" if x>0 else "降" if x<0 else "平" for x in f.close.diff().tail(5)])
    for r, value in zip(rows,f.ema20):
        if math.isfinite(value):
            r["ema"] = round(value,4)
    return dict(rows=rows, signal=signal, bias=bias, price=c, prev=prev, change=100*(c/prev-1),
                rsi=rsi, ema=ema, atr=atr, low=low, high=high, volume=volume,
                higher=higher, context=context, pos=signal["区间百分位"], asof=last["end"])
