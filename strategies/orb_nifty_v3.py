"""orb_nifty v1: opening-range breakout on hourly NIFTY bars.

Opening range = the first `or_bars` hourly bars (09:15-10:15 by default).
Go long when a later bar closes above the range high, short when it closes below
the range low. Stop sits `stop_frac` of the range back from the breakout side.
Target is `rr` times the initial risk; anything still open exits at the close.
One trade per session; no entries after bar `last_entry_bar`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine import features as F
from engine.strategy_base import StrategyBase


class Strategy(StrategyBase):
    description = "Opening-range breakout, 1 trade/day, stop inside the range, fixed R target"
    default_params = {
        "or_bars": 1,
        "stop_frac": 1.0,
        "rr": 2.0,
        "last_entry_bar": 4,
        "max_range_factor": 1.5,
    }
    param_grid = {
        "stop_frac": [0.5, 0.75, 1.0],
        "rr": [1.5, 2.0, 3.0],
        "last_entry_bar": [3, 4, 5],
        "max_range_factor": [1.2, 1.5, 2.0],
    }

    def generate(self, bars: pd.DataFrame, p: dict) -> pd.DataFrame:
        # opening range high/low and width
        or_hi, or_lo = F.opening_range(bars, p["or_bars"])
        rng = or_hi - or_lo

        # recent average opening range width (5‑day rolling mean, lagged)
        # compute daily range value (same for all bars of a session)
        day_range = rng.where(F.bar_of_day(bars) == p["or_bars"])
        # series indexed by session date
        daily_range = day_range.groupby(bars["date"]).first()
        # rolling mean of previous 5 days, shifted to avoid look‑ahead
        avg_recent = daily_range.rolling(window=5, min_periods=1).mean().shift(1)
        # map back to each bar
        avg_recent_bar = bars["date"].map(avg_recent)

        k = F.bar_of_day(bars)
        close = bars["close"]

        # basic entry window
        window = (k >= p["or_bars"]) & (k <= p["last_entry_bar"]) & rng.gt(0)

        # long entry only if range not too wide
        long_ok = avg_recent_bar.isna() | (rng <= p["max_range_factor"] * avg_recent_bar)
        long_ = window & long_ok & (close > or_hi)

        short = window & (close < or_lo)

        sig = pd.Series(np.where(long_, 1, np.where(short, -1, 0)), index=bars.index)
        # one trade per day: keep only the first breakout bar of each session
        first = sig.ne(0) & (sig.ne(0).groupby(bars["date"]).cumsum() == 1)
        sig = sig.where(first, 0)

        stop = np.where(
            sig == 1,
            or_hi - p["stop_frac"] * rng,
            np.where(sig == -1, or_lo + p["stop_frac"] * rng, np.nan),
        )
        reason = np.where(
            sig == 1,
            "or_break_up",
            np.where(sig == -1, "or_break_down", ""),
        )
        return pd.DataFrame(
            {"signal": sig.astype(int), "stop": stop, "rr": float(p["rr"]), "reason": reason},
            index=bars.index,
        )
