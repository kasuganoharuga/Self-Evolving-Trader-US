"""Deterministic synthetic candles for UI and indicator tests. Never use as market data."""
from math import sin
from pathlib import Path
import time
from usdesk import market as m


def sample(symbol="AAPL",idx=1):
    now=int(time.time())
    sessions=[op for op,cl in m.DAYS.values() if cl+m.BUFFER<=now][-500:]
    intraday=[t for t in m.SLOTS if t+1800+m.BUFFER<=now][-390:]
    bars={}
    for tf,stamps in (("30m",intraday),("1d",sessions)):
        prices=[round(95+idx+sin(i/8)+i/100,2) for i in range(len(stamps))]
        bars[tf]=dict(time=stamps,open=prices[:],close=[x+.12 for x in prices],
                      high=[x+.68 for x in prices],low=[x-.72 for x in prices],
                      volume=[1000+i for i in range(len(stamps))])
    return dict(symbol=symbol,venue="NASDAQ",conid=idx,received=now,source="SYNTHETIC TEST",
                name="Example "+symbol,bars=bars)


def candles(folder,symbols):
    root=Path(folder)
    if root.resolve()==(m.ROOT/"local").resolve():
        raise RuntimeError("Use a temporary fixture directory")
    for idx,symbol in enumerate(symbols,1):
        m.save(root/(symbol+".json"),sample(symbol,idx))
    return root
