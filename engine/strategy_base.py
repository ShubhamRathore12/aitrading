"""Strategy contract and loader.

A strategy is one file in strategies/<version>.py that defines `class Strategy(StrategyBase)`.
`generate(bars, p)` returns a DataFrame aligned to `bars` with:

    signal : int    1 = go long, -1 = go short, 0 = nothing. Decided at the CLOSE of the bar.
    stop   : float  protective stop price (required when signal != 0)
    rr     : float  take-profit as a multiple of initial risk (0 or NaN = no target, exit at EOD)
    reason : str    why the signal fired, or why it was skipped (stored with every trade)

The backtester enters at the OPEN of the next bar of the same session.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .config import STRATEGY_DIR

REQUIRED = ["signal", "stop", "rr", "reason"]


class StrategyBase:
    name: str = "base"
    description: str = ""
    default_params: Dict[str, Any] = {}
    param_grid: Dict[str, List[Any]] = {}

    def generate(self, bars: pd.DataFrame, p: Dict[str, Any]) -> pd.DataFrame:
        raise NotImplementedError

    def params(self, overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        out = dict(self.default_params)
        out.update(overrides or {})
        return out

    def compute(self, bars: pd.DataFrame, overrides: Optional[Dict[str, Any]] = None) -> pd.DataFrame:
        out = self.generate(bars, self.params(overrides))
        if not isinstance(out, pd.DataFrame):
            raise TypeError("generate() must return a DataFrame")
        missing = [c for c in REQUIRED if c not in out.columns]
        if missing:
            raise ValueError(f"generate() output missing columns {missing}")
        if len(out) != len(bars) or not out.index.equals(bars.index):
            raise ValueError("generate() output must be aligned to the input bars")
        out = out[REQUIRED].copy()
        out["signal"] = out["signal"].fillna(0).astype(int).clip(-1, 1)
        out["rr"] = out["rr"].astype(float).fillna(0.0)
        out["stop"] = out["stop"].astype(float)
        out["reason"] = out["reason"].fillna("").astype(str)
        bad = (out["signal"] != 0) & out["stop"].isna()
        out.loc[bad, "signal"] = 0
        return out


def strategy_path(version: str) -> Path:
    return STRATEGY_DIR / f"{version}.py"


def load_strategy(version: str, path: Optional[Path] = None) -> StrategyBase:
    path = path or strategy_path(version)
    if not path.exists():
        raise FileNotFoundError(path)
    spec = importlib.util.spec_from_file_location(f"strategies.{version}", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    cls = getattr(mod, "Strategy", None)
    if cls is None or not issubclass(cls, StrategyBase):
        raise TypeError(f"{path} must define `class Strategy(StrategyBase)`")
    s = cls()
    s.name = version
    return s


def empty_signals(bars: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({"signal": np.zeros(len(bars), dtype=int), "stop": np.nan,
                         "rr": 0.0, "reason": ""}, index=bars.index)
