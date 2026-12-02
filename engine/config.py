"""Central configuration.

The validation thresholds (GateConfig) live here, outside the strategies/ folder.
Research agents can only write strategy files, and the static checker blocks
strategy code from importing this module, so a candidate cannot loosen the gate
that judges it.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
STRATEGY_DIR = ROOT / "strategies"
RESEARCH_DIR = DATA_DIR / "research"
DB_PATH = DATA_DIR / "trades.db"
REGISTRY_PATH = DATA_DIR / "registry.json"

TIMEZONE = "Asia/Kolkata"
DEFAULT_SYMBOL = "^NSEI"      # NIFTY 50 index, used as a proxy for NIFTY futures
DEFAULT_INTERVAL = "1h"       # yfinance keeps about 730 days of hourly bars

MODEL = "claude-opus-5-5"


@dataclass(frozen=True)
class CostModel:
    """Round-trip friction, in the instrument's price points.

    cost_bps_per_side approximates STT, exchange charges, stamp duty, GST and
    brokerage on an index-futures lot. slippage_pts is charged against you on
    market entries, stop exits and end-of-day exits. Index data has no bid/ask,
    so spread_pts is an assumed half-spread already included in slippage.
    """
    cost_bps_per_side: float = 1.5
    slippage_pts: float = 1.0
    spread_pts: float = 0.5

    def scaled(self, k: float) -> "CostModel":
        return replace(self, cost_bps_per_side=self.cost_bps_per_side * k,
                       slippage_pts=self.slippage_pts * k, spread_pts=self.spread_pts * k)


@dataclass(frozen=True)
class GateConfig:
    in_sample_frac: float = 0.6          # agents only ever see this part of history
    min_trades_oos: int = 30
    min_oos_expectancy_r: float = 0.0
    min_oos_profit_factor: float = 1.1
    wf_windows: int = 6
    wf_min_pass: int = 4                 # windows with positive expectancy
    wf_train_days: int = 120
    wf_max_combos: int = 40
    stability_min_frac_positive: float = 0.7
    stability_min_ratio: float = 0.5     # median neighbour expectancy / base
    cost_stress_mult: float = 2.0
    mc_sims: int = 1000
    mc_max_dd_r_p95: float = 15.0
    mc_max_prob_loss: float = 0.10
    lookahead_cuts: int = 40
    require_beats_parent: bool = True
    seed: int = 7
    # "Last 1 month" health check. Reported next to the gate, never instead of it:
    # one month of one-trade-a-day data is ~20 trades, too few to prove an edge alone.
    recent_days: int = 30
    recent_min_trades: int = 10
    recent_min_expectancy_r: float = 0.0
    recent_min_profit_factor: float = 1.1


@dataclass(frozen=True)
class PaperConfig:
    min_trades_for_promotion: int = 20
    min_days_for_promotion: int = 20


@dataclass
class Settings:
    symbol: str = DEFAULT_SYMBOL
    interval: str = DEFAULT_INTERVAL
    costs: CostModel = field(default_factory=CostModel)
    gate: GateConfig = field(default_factory=GateConfig)
    paper: PaperConfig = field(default_factory=PaperConfig)


def ensure_dirs() -> None:
    for d in (DATA_DIR, RAW_DIR, STRATEGY_DIR, RESEARCH_DIR):
        d.mkdir(parents=True, exist_ok=True)
