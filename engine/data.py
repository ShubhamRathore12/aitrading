"""Data layer: download, normalise and cache OHLCV bars.

yfinance only serves ~730 days of hourly bars, so every fetch is merged into the
local parquet cache. Running `fetch` regularly lets history grow past that limit.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .config import RAW_DIR, TIMEZONE, ensure_dirs

COLUMNS = ["open", "high", "low", "close", "volume"]


def _cache_path(symbol: str, interval: str) -> Path:
    safe = symbol.replace("^", "IDX_").replace("/", "_").replace("=", "_")
    return RAW_DIR / f"{safe}_{interval}.parquet"


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Lower-case OHLCV columns, IST index, a `date` (session) column, no junk rows."""
    df = df.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(c).lower().replace(" ", "_") for c in df.columns]
    missing = [c for c in ["open", "high", "low", "close"] if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    df = df[COLUMNS].astype(float)
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize(TIMEZONE) if idx.tz is None else idx.tz_convert(TIMEZONE)
    df.index = idx
    df.index.name = "time"
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df["high"] >= df["low"]) & (df["close"] > 0)]
    df["date"] = df.index.normalize().tz_localize(None).date
    return df


def fetch(symbol: str, interval: str = "1h", period: str = "730d") -> pd.DataFrame:
    """Download from yfinance and merge into the cache. Returns the full cached history."""
    import yfinance as yf

    ensure_dirs()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        raw = yf.download(symbol, period=period, interval=interval,
                          progress=False, auto_adjust=False)
    if raw is None or raw.empty:
        raise RuntimeError(f"yfinance returned no data for {symbol} {interval}")
    new = normalize(raw)
    # drop bars that have not closed yet (yfinance returns the forming bar intraday)
    bar_len = pd.Timedelta(interval.replace("m", "min")) if interval.endswith("m") else pd.Timedelta(interval)
    now = pd.Timestamp.now(tz=TIMEZONE)
    session_close = new.index.normalize() + pd.Timedelta(hours=15, minutes=30)
    bar_end = (new.index + bar_len).where(new.index + bar_len < session_close, session_close)
    new = new[bar_end <= now]
    path = _cache_path(symbol, interval)
    if path.exists():
        old = pd.read_parquet(path)
        new = pd.concat([old[COLUMNS], new[COLUMNS]])
        new = normalize(new)
    new[COLUMNS].to_parquet(path)
    return new


def load(symbol: str, interval: str = "1h") -> pd.DataFrame:
    path = _cache_path(symbol, interval)
    if not path.exists():
        raise FileNotFoundError(
            f"No cached data for {symbol} {interval}. Run: python -m engine fetch --symbol {symbol}")
    return normalize(pd.read_parquet(path))


def load_csv(path: str, time_col: str = "time") -> pd.DataFrame:
    """Load your own OHLCV CSV (columns: time, open, high, low, close[, volume])."""
    df = pd.read_csv(path, parse_dates=[time_col]).set_index(time_col)
    return normalize(df)


def synthetic(days: int = 400, bars_per_day: int = 7, seed: int = 0,
              start: str = "2023-01-02", drift: float = 0.0) -> pd.DataFrame:
    """Random-walk intraday bars on an NSE-like schedule. Used by tests and demos."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=days)
    rows, price = [], 20000.0
    for d in dates:
        price *= np.exp(rng.normal(0, 0.006))  # overnight gap
        vol = 0.003 * (1.6 if rng.random() < 0.3 else 1.0)
        for b in range(bars_per_day):
            t = pd.Timestamp(d) + pd.Timedelta(hours=9, minutes=15) + pd.Timedelta(hours=b)
            o = price
            path = o * np.exp(np.cumsum(rng.normal(drift, vol / 3, 4)))
            c = path[-1]
            h = max(o, path.max()) * (1 + abs(rng.normal(0, vol / 6)))
            l = min(o, path.min()) * (1 - abs(rng.normal(0, vol / 6)))
            rows.append((t, o, h, l, c, 0.0))
            price = c
    df = pd.DataFrame(rows, columns=["time"] + COLUMNS).set_index("time")
    return normalize(df)


def split_by_days(bars: pd.DataFrame, frac: float):
    """(in_sample_end_date, oos_start_date) for a chronological split by session."""
    days = sorted(bars["date"].unique())
    k = max(1, min(len(days) - 1, int(len(days) * frac)))
    return days[k - 1], days[k]


def date_slice(bars: pd.DataFrame, start=None, end=None) -> pd.DataFrame:
    m = np.ones(len(bars), dtype=bool)
    if start is not None:
        m &= bars["date"].values >= start
    if end is not None:
        m &= bars["date"].values <= end
    return bars[m]


def last_bar_of_day(bars: pd.DataFrame) -> np.ndarray:
    d = bars["date"].values
    out = np.ones(len(d), dtype=bool)
    out[:-1] = d[:-1] != d[1:]
    # the newest session may still be trading: its last bar is not the close yet
    if len(d) and bars.index[-1].hour * 60 + bars.index[-1].minute < 15 * 60 + 15:
        out[-1] = False
    return out


__all__ = ["fetch", "load", "load_csv", "synthetic", "normalize", "split_by_days",
           "date_slice", "last_bar_of_day"]
