"""Causal feature helpers for strategies.

Every function here returns, for bar t, a value computed only from bars <= t
(daily features use the previous completed session). Strategies should build
signals from these helpers; the validator's look-ahead test checks the result.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def true_range(bars: pd.DataFrame) -> pd.Series:
    prev_close = bars["close"].shift(1)
    return pd.concat([
        bars["high"] - bars["low"],
        (bars["high"] - prev_close).abs(),
        (bars["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)


def atr(bars: pd.DataFrame, n: int = 14) -> pd.Series:
    """Bar-level ATR (simple mean of true range over n bars)."""
    return true_range(bars).rolling(n, min_periods=n).mean()


def ema(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(span=n, adjust=False).mean()


def rolling_median(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(n, min_periods=max(2, n // 2)).median()


def bar_of_day(bars: pd.DataFrame) -> pd.Series:
    """0 for the first bar of each session, 1 for the second, ..."""
    return bars.groupby("date").cumcount()


def opening_range(bars: pd.DataFrame, n_bars: int = 1):
    """(or_high, or_low) of the first n_bars of the session.

    NaN until the n-th bar has closed, so it is never known early.
    """
    idx = bar_of_day(bars)
    inside = idx < n_bars
    hi = bars["high"].where(inside).groupby(bars["date"]).cummax()
    lo = bars["low"].where(inside).groupby(bars["date"]).cummin()
    hi = hi.groupby(bars["date"]).ffill()
    lo = lo.groupby(bars["date"]).ffill()
    ready = idx >= n_bars - 1
    return hi.where(ready), lo.where(ready)


def _daily(bars: pd.DataFrame) -> pd.DataFrame:
    g = bars.groupby("date")
    return pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(),
                         "low": g["low"].min(), "close": g["close"].last()})


def _to_bars(bars: pd.DataFrame, daily_series: pd.Series) -> pd.Series:
    return pd.Series(bars["date"].map(daily_series).values, index=bars.index, dtype=float)


def prev_day_close(bars: pd.DataFrame) -> pd.Series:
    return _to_bars(bars, _daily(bars)["close"].shift(1))


def daily_atr(bars: pd.DataFrame, n: int = 14) -> pd.Series:
    """ATR of completed sessions, as known at today's open (yesterday's value)."""
    d = _daily(bars)
    tr = true_range(d)
    return _to_bars(bars, tr.rolling(n, min_periods=n).mean().shift(1))


def gap_pct(bars: pd.DataFrame) -> pd.Series:
    """Today's open vs yesterday's close, in percent."""
    d = _daily(bars)
    return _to_bars(bars, (d["open"] / d["close"].shift(1) - 1.0) * 100.0)


def vol_regime(bars: pd.DataFrame, n: int = 14, lookback: int = 60) -> pd.Series:
    """'high_vol' when yesterday's daily ATR is above its rolling median, else 'low_vol'."""
    d = _daily(bars)
    a = true_range(d).rolling(n, min_periods=n).mean().shift(1)
    med = a.rolling(lookback, min_periods=20).median()
    lab = pd.Series(np.where(a > med, "high_vol", "low_vol"), index=d.index)
    lab[a.isna() | med.isna()] = "unknown"
    return pd.Series(bars["date"].map(lab).values, index=bars.index)


__all__ = ["true_range", "atr", "ema", "rolling_median", "bar_of_day", "opening_range",
           "prev_day_close", "daily_atr", "gap_pct", "vol_regime"]
