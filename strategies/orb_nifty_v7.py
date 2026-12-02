"""orb_nifty v1: opening-range breakout on hourly NIFTY bars.

Opening range = the first `or_bars` hourly bars (09:15-10:15 by default).
Go long when a later bar closes above the range high, short when it closes below
the range low. Stop sits `stop_frac` of the range back from the breakout side,
augmented by a volatility buffer based on recent ATR. Target is `rr` times the
initial risk; anything still open exits at the close.
One trade per session; no entries after bar `last_entry_bar`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine import features as F
from engine.strategy_base import StrategyBase


class Strategy(StrategyBase):
    description = "Opening-range breakout, 1 trade/day, stop inside the range, fixed R target with volatility buffer"
    default_params = {"or_bars": 1, "stop_frac": 1.0, "rr": 2.0, "last_entry_bar": 4, "vol_buffer": 0.5}
    param_grid = {
        "stop_frac": [0.5, 0.75, 1.0],
        "rr": [1.5, 2.0, 3.0],
        "last_entry_bar": [3, 4, 5],
        "vol_buffer": [0.0, 0.5, 1.0],
    }

    def generate(self, bars: pd.DataFrame, p: dict) -> pd.DataFrame:
        # opening range high/low
        or_hi, or_lo = F.opening_range(bars, p["or_bars"])
        rng = or_hi - or_lo

        # recent ATR for volatility buffer (14‑bar look‑back)
        atr = F.atr(bars, 14)

        k = F.bar_of_day(bars)
        close = bars["close"]

        # allowed entry window and positive range
        window = (k >= p["or_bars"]) & (k <= p["last_entry_bar"]) & rng.gt(0)

        long_ = window & (close > or_hi)
        short = window & (close < or_lo)

        # raw signal (may have multiple per session)
        sig = pd.Series(np.where(long_, 1, np.where(short, -1, 0)), index=bars.index)

        # keep only first breakout per session
        first = sig.ne(0) & (sig.ne(0).groupby(bars["date"]).cumsum() == 1)
        sig = sig.where(first, 0)

        # stop price with volatility buffer
        stop_dist = p["stop_frac"] * rng + p["vol_buffer"] * atr
        stop = np.where(
            sig == 1,
            or_hi - stop_dist,
            np.where(sig == -1, or_lo + stop_dist, np.nan),
        )

        reason = np.where(sig == 1, "or_break_up", np.where(sig == -1, "or_break_down", ""))

        return pd.DataFrame(
            {"signal": sig.astype(int), "stop": stop, "rr": float(p["rr"]), "reason": reason},
            index=bars.index,
        )