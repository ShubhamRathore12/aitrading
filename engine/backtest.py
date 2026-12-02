"""Bar-by-bar backtester with costs, slippage and full trade records.

Fill rules (deliberately pessimistic):
  * signal at the close of bar t -> market entry at the open of bar t+1 (same session only)
  * entry and stop/EOD exits pay slippage; targets fill at the target price
  * if a bar's open gaps through the stop, the fill is the open, not the stop
  * if stop and target are both inside one bar, the stop is assumed hit first
  * every position is flat by the close of its session
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from . import features as F
from .config import CostModel
from .data import last_bar_of_day
from .strategy_base import StrategyBase

TRADE_COLUMNS = [
    "id", "symbol", "strategy", "mode", "direction", "session", "regime", "weekday",
    "entry_time", "entry_price", "stop", "target", "risk_pts", "entry_reason",
    "exit_time", "exit_price", "exit_reason", "bars_held", "spread_pts", "slippage_pts",
    "cost_pts", "pnl_pts", "r", "mae_r", "mfe_r", "tags",
]


@dataclass
class BacktestResult:
    trades: pd.DataFrame
    params: Dict[str, Any]
    start: Any
    end: Any
    n_days: int

    @property
    def r(self) -> pd.Series:
        return self.trades["r"] if len(self.trades) else pd.Series(dtype=float)


def _tags(gap: float) -> List[str]:
    tags = []
    if np.isfinite(gap):
        if gap > 0.5:
            tags.append("gap_up")
        elif gap < -0.5:
            tags.append("gap_down")
    return tags


def run_backtest(bars: pd.DataFrame, strategy: StrategyBase, params: Optional[Dict[str, Any]] = None,
                 costs: CostModel = CostModel(), start=None, end=None, symbol: str = "",
                 mode: str = "backtest", signals: Optional[pd.DataFrame] = None) -> BacktestResult:
    """Run `strategy` over `bars`, taking entries only on sessions in [start, end].

    Signals are computed on bars up to `end`, so the strategy has its full warm-up
    history but nothing from after the test window.
    """
    if end is not None:
        bars = bars[bars["date"].values <= end]
    p = strategy.params(params)
    sig = signals if signals is not None else strategy.compute(bars, p)

    o, h, l, c = (bars[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    dates = bars["date"].to_numpy()
    times = bars.index
    eod = last_bar_of_day(bars)
    s_sig = sig["signal"].to_numpy(int)
    s_stop = sig["stop"].to_numpy(float)
    s_rr = sig["rr"].to_numpy(float)
    s_reason = sig["reason"].to_numpy(object)
    regime = F.vol_regime(bars).to_numpy(object)
    gap = F.gap_pct(bars).to_numpy(float)
    in_window = np.ones(len(bars), dtype=bool)
    if start is not None:
        in_window &= dates >= start

    slip = costs.slippage_pts
    bps = costs.cost_bps_per_side / 1e4
    rows: List[Dict[str, Any]] = []
    pos: Optional[Dict[str, Any]] = None

    for i in range(len(bars)):
        if pos is not None:
            d = pos["dir"]
            pos["worst"] = min(pos["worst"], d * ((l[i] if d == 1 else h[i]) - pos["entry"]))
            pos["best"] = max(pos["best"], d * ((h[i] if d == 1 else l[i]) - pos["entry"]))
            exit_px, why = None, None
            stop_hit = l[i] <= pos["stop"] if d == 1 else h[i] >= pos["stop"]
            tgt = pos["target"]
            tgt_hit = tgt is not None and (h[i] >= tgt if d == 1 else l[i] <= tgt)
            if stop_hit:
                gapped = o[i] <= pos["stop"] if d == 1 else o[i] >= pos["stop"]
                base = o[i] if gapped else pos["stop"]
                exit_px, why = base - d * slip, "stop"
            elif tgt_hit:
                gapped = o[i] >= tgt if d == 1 else o[i] <= tgt
                exit_px, why = (o[i] if gapped else tgt), "target"
            elif eod[i]:
                exit_px, why = c[i] - d * slip, "eod"
            if exit_px is not None:
                risk = pos["risk"]
                cost = (pos["entry"] + exit_px) * bps
                pnl = d * (exit_px - pos["entry"]) - cost
                rows.append({
                    "id": f"T-{len(rows) + 1:05d}", "symbol": symbol, "strategy": strategy.name,
                    "mode": mode, "direction": "long" if d == 1 else "short",
                    "session": times[pos["i"]].strftime("%H:%M"), "regime": pos["regime"],
                    "weekday": times[pos["i"]].strftime("%a"),
                    "entry_time": times[pos["i"]].isoformat(), "entry_price": pos["entry"],
                    "stop": pos["stop"], "target": tgt if tgt is not None else np.nan,
                    "risk_pts": risk, "entry_reason": pos["reason"],
                    "exit_time": times[i].isoformat(), "exit_price": exit_px, "exit_reason": why,
                    "bars_held": i - pos["i"] + 1, "spread_pts": costs.spread_pts,
                    "slippage_pts": slip * (2 if why != "target" else 1), "cost_pts": cost,
                    "pnl_pts": pnl, "r": pnl / risk,
                    "mae_r": min(0.0, pos["worst"]) / risk, "mfe_r": max(0.0, pos["best"]) / risk,
                    "tags": ",".join(pos["tags"]),
                })
                pos = None

        if pos is None and s_sig[i] != 0 and not eod[i] and i + 1 < len(bars) and in_window[i]:
            d = int(s_sig[i])
            entry = o[i + 1] + d * slip
            stop = s_stop[i]
            risk = d * (entry - stop)
            if not np.isfinite(risk) or risk <= 0:
                continue  # opened beyond the stop: no trade
            rr = s_rr[i]
            pos = {"i": i + 1, "dir": d, "entry": entry, "stop": stop, "risk": risk,
                   "target": entry + d * rr * risk if rr and rr > 0 else None,
                   "reason": s_reason[i], "regime": regime[i], "tags": _tags(gap[i]),
                   "worst": 0.0, "best": 0.0}

    trades = pd.DataFrame(rows, columns=TRADE_COLUMNS)
    used = dates[in_window]
    return BacktestResult(trades=trades, params=p,
                          start=used[0] if len(used) else None,
                          end=used[-1] if len(used) else None,
                          n_days=int(len(np.unique(used))))
