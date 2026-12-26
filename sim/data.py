# Modified 2026-12-26 for US Desk. See NOTICE.md for upstream and license.
import pandas as pd


def _ema(close: pd.Series, n: int) -> pd.Series:
    """EMA。递推只依赖过去的收盘价，无未来函数。
    第 i 根的值只用到 close[0..i]。"""
    return close.ewm(span=n, adjust=False, min_periods=n).mean()


def _atr(df: pd.DataFrame, n: int) -> pd.Series:
    """Wilder ATR。"""
    h, l, c = df["high"], df["low"], df["close"]
    prev_c = c.shift(1)
    tr = pd.concat([h - l, (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()
