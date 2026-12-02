"""Paper trading for approved versions, kept separate from research.

`paper start` records a start date. Each `paper run` refreshes data and replays the
strategy over sessions since that date, using the same fill model as the backtester,
and stores the trades with mode='paper'. Nothing here sends orders to a broker.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Dict

import pandas as pd

from . import memory, registry
from .backtest import run_backtest
from .config import Settings
from .evaluate import metrics
from .strategy_base import load_strategy


def start(version: str) -> Dict[str, Any]:
    e = registry.get(version)
    if e["status"] not in ("approved", "paper"):
        raise PermissionError(f"{version} is '{e['status']}'. Only versions that passed validation can paper trade.")
    if e["status"] == "paper" and e.get("paper_start"):
        return e
    return registry.update(version, status="paper", paper_start=str(date.today()))


def run(version: str, bars: pd.DataFrame, settings: Settings) -> Dict[str, Any]:
    e = registry.get(version)
    if e["status"] not in ("paper", "live_ready"):
        raise PermissionError(f"{version} is not paper trading. Run: python -m engine paper start {version}")
    begin = date.fromisoformat(e["paper_start"])
    strat = load_strategy(version)
    res = run_backtest(bars, strat, costs=settings.costs, start=begin, symbol=settings.symbol, mode="paper")
    memory.save_run(f"paper:{version}", res.trades, version, "paper", settings.symbol,
                    res.start, res.end, res.params)
    m = metrics(res.trades, res.n_days)

    # what the strategy wants to do on the most recent closed bar
    sig = strat.compute(bars).iloc[-1]
    pending = None
    if int(sig["signal"]) != 0:
        pending = {"bar": str(bars.index[-1]), "direction": "long" if sig["signal"] > 0 else "short",
                   "stop": float(sig["stop"]), "rr": float(sig["rr"]), "reason": sig["reason"]}

    sessions = res.n_days
    alerts = []
    if m["trades"] >= 10 and m["expectancy_r"] < 0:
        alerts.append("paper expectancy is negative: possible decay, consider retiring")
    val = e.get("validation") or {}
    return {"version": version, "since": str(begin), "sessions": sessions, "metrics": m,
            "pending_signal": pending, "alerts": alerts, "validated": val.get("approved")}


def promote(version: str, settings: Settings) -> Dict[str, Any]:
    """Human-triggered: mark a paper version live_ready if it has enough healthy paper history."""
    e = registry.get(version)
    if e["status"] != "paper":
        raise PermissionError(f"{version} is '{e['status']}', must be in paper first")
    t = memory.load_trades(run_id=f"paper:{version}")
    m = metrics(t) if len(t) else metrics(pd.DataFrame(columns=["r"]))
    days = (date.today() - date.fromisoformat(e["paper_start"])).days
    cfg = settings.paper
    if m["trades"] < cfg.min_trades_for_promotion or days < cfg.min_days_for_promotion:
        raise PermissionError(f"needs >= {cfg.min_trades_for_promotion} paper trades and "
                              f">= {cfg.min_days_for_promotion} days (has {m['trades']} trades, {days} days)")
    if m["expectancy_r"] <= 0:
        raise PermissionError(f"paper expectancy {m['expectancy_r']:+.3f}R is not positive")
    return registry.update(version, status="live_ready")
