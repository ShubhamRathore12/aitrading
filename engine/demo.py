"""Offline demo on synthetic bars: backtest, evaluate and validate the baseline (no API calls)."""
from __future__ import annotations

from .backtest import run_backtest
from .config import Settings
from .data import synthetic
from .evaluate import format_report, report
from .strategy_base import load_strategy
from .validate import validate


def run_demo() -> int:
    s = Settings()
    bars = synthetic(days=500, seed=1)
    strat = load_strategy("orb_nifty_v1")
    res = run_backtest(bars, strat, costs=s.costs, symbol="SYNTH")
    print(format_report(report(res.trades, res.n_days), "orb_nifty_v1 on synthetic random walk"))
    print()
    print(validate("orb_nifty_v1", strat, bars, s.costs, s.gate).format())
    print("\nA random walk has no edge, so the gate should reject it.")
    return 0
