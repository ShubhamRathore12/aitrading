"""Independent validation gate. Plain code with fixed thresholds; no LLM involved.

A candidate is APPROVED only if every check passes:
  lookahead        signals unchanged when future bars are removed
  out_of_sample    profitable on the held-out period the research agents never saw
  walk_forward     re-optimised on rolling train windows, profitable on most test windows
  param_stability  neighbouring parameter values still work (a plateau, not a spike)
  cost_stress      still profitable out-of-sample with costs and slippage doubled
  monte_carlo      bootstrapped trade sequences keep drawdown and loss probability in bounds
  beats_parent     out-of-sample expectancy at least matches the version it replaces

Separately, every validation also reports a "last 1 month" check (recent_*
settings in GateConfig). It shows whether the strategy is working right now,
but does not decide approval: ~20 trades cannot tell skill from luck.
"""
from __future__ import annotations

import itertools
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .backtest import run_backtest
from .config import CostModel, GateConfig
from .data import split_by_days
from .evaluate import max_drawdown, metrics
from .safety import lookahead_check
from .strategy_base import StrategyBase


@dataclass
class Check:
    name: str
    passed: bool
    detail: str
    data: Dict[str, Any] = field(default_factory=dict)


def _compact(c: Check) -> Dict[str, Any]:
    """Small, JSON-friendly slice of a check's data, kept in the registry for the dashboard."""
    d = c.data or {}
    if c.name == "walk_forward" and d.get("windows"):
        return {"windows": [{k: w[k] for k in ("train", "test", "trades", "expectancy_r", "passed")}
                            for w in d["windows"]]}
    if c.name == "monte_carlo" and d.get("fan"):
        step = max(1, len(d["fan"][0]) // 80)
        return {"fan": [[round(float(x), 2) for x in row[::step]] for row in d["fan"]]}
    if c.name == "last_month":
        return d
    if c.name == "param_stability" and d.get("neighbours"):
        return {"base": d.get("base"), "neighbours": d["neighbours"]}
    return {}


@dataclass
class ValidationResult:
    version: str
    approved: bool
    checks: List[Check]
    is_end: Any
    oos_start: Any
    last_month: Optional[Check] = None

    def summary(self) -> Dict[str, Any]:
        out = {"version": self.version, "approved": self.approved,
               "is_end": str(self.is_end), "oos_start": str(self.oos_start),
               "checks": [{**{k: v for k, v in asdict(c).items() if k != "data"}, "data": _compact(c)}
                          for c in self.checks]}
        if self.last_month is not None:
            c = self.last_month
            out["last_month"] = {"name": c.name, "passed": c.passed, "detail": c.detail, "data": _compact(c)}
        return out

    def failed(self) -> List[str]:
        return [c.name for c in self.checks if not c.passed]

    def format(self) -> str:
        lines = [f"CANDIDATE: {self.version}"]
        for c in self.checks:
            lines.append(f"  {'PASS' if c.passed else 'FAIL'}  {c.name:<16} {c.detail}")
        if self.last_month is not None:
            c = self.last_month
            lines.append(f"LAST 1 MONTH: {'PASSED' if c.passed else 'FAILED'}  {c.detail}")
        lines.append(f"FINAL STATUS: {'APPROVED' if self.approved else 'REJECTED'}")
        return "\n".join(lines)


def _grid(strategy: StrategyBase, max_combos: int, seed: int) -> List[Dict[str, Any]]:
    keys = list(strategy.param_grid)
    if not keys:
        return [{}]
    combos = [dict(zip(keys, v)) for v in itertools.product(*(strategy.param_grid[k] for k in keys))]
    if len(combos) > max_combos:
        rng = np.random.default_rng(seed)
        idx = rng.choice(len(combos), size=max_combos, replace=False)
        combos = [combos[i] for i in sorted(idx)]
    return combos


def _exp(res) -> float:
    return float(res.trades["r"].mean()) if len(res.trades) else float("nan")


def check_out_of_sample(strategy, bars, costs, gate, oos_start) -> Check:
    res = run_backtest(bars, strategy, costs=costs, start=oos_start)
    m = metrics(res.trades, res.n_days)
    ok = (m["trades"] >= gate.min_trades_oos and m["expectancy_r"] > gate.min_oos_expectancy_r
          and m["profit_factor"] >= gate.min_oos_profit_factor)
    return Check("out_of_sample", ok,
                 f"{m['trades']} trades, {m['expectancy_r']:+.3f}R avg, PF {m['profit_factor']:.2f}",
                 {"metrics": m})


def check_walk_forward(strategy, bars, costs, gate) -> Check:
    days = sorted(bars["date"].unique())
    test_total = len(days) - gate.wf_train_days
    if test_total < gate.wf_windows * 10:
        return Check("walk_forward", False, f"not enough history ({len(days)} sessions)")
    size = test_total // gate.wf_windows
    combos = _grid(strategy, gate.wf_max_combos, gate.seed)
    windows, stitched = [], []
    for w in range(gate.wf_windows):
        t0 = gate.wf_train_days + w * size
        t1 = len(days) - 1 if w == gate.wf_windows - 1 else t0 + size - 1
        tr0 = days[t0 - gate.wf_train_days]
        tr1, te0, te1 = days[t0 - 1], days[t0], days[t1]
        best, best_score = strategy.default_params, -np.inf
        for p in combos:
            r = run_backtest(bars, strategy, p, costs, start=tr0, end=tr1)
            if len(r.trades) < 10:
                continue
            score = _exp(r)
            if score > best_score:
                best, best_score = p, score
        test = run_backtest(bars, strategy, best, costs, start=te0, end=te1)
        e = _exp(test)
        windows.append({"train": f"{tr0}..{tr1}", "test": f"{te0}..{te1}", "params": best,
                        "trades": len(test.trades), "expectancy_r": e,
                        "passed": bool(np.isfinite(e) and e > 0)})
        stitched.extend(test.trades["r"].tolist())
    n_pass = sum(w["passed"] for w in windows)
    stitched_exp = float(np.mean(stitched)) if stitched else 0.0
    ok = n_pass >= gate.wf_min_pass and stitched_exp > 0
    return Check("walk_forward", ok,
                 f"{n_pass} of {len(windows)} windows positive, stitched {stitched_exp:+.3f}R",
                 {"windows": windows, "stitched_r": stitched})


def check_param_stability(strategy, bars, costs, gate, is_end) -> Check:
    base_p = strategy.params()
    base = _exp(run_backtest(bars, strategy, base_p, costs, end=is_end))
    neighbours = []
    for k, values in strategy.param_grid.items():
        vals = sorted(values)
        cur = base_p.get(k)
        if cur in vals:
            i = vals.index(cur)
            cand = [vals[j] for j in (i - 1, i + 1) if 0 <= j < len(vals)]
        else:
            cand = vals[:2]
        for v in cand:
            p = dict(base_p, **{k: v})
            neighbours.append({"param": k, "value": v,
                               "expectancy_r": _exp(run_backtest(bars, strategy, p, costs, end=is_end))})
    if not neighbours:
        return Check("param_stability", False, "strategy has no param_grid to test")
    exps = np.array([n["expectancy_r"] for n in neighbours], dtype=float)
    exps = np.nan_to_num(exps, nan=-1.0)
    frac_pos = float((exps > 0).mean())
    ratio = float(np.median(exps) / base) if base and base > 0 else 0.0
    ok = bool(base > 0 and frac_pos >= gate.stability_min_frac_positive and ratio >= gate.stability_min_ratio)
    return Check("param_stability", ok,
                 f"base {base:+.3f}R, {frac_pos:.0%} of {len(exps)} neighbours positive, "
                 f"median/base {ratio:.2f}", {"neighbours": neighbours, "base": base})


def check_cost_stress(strategy, bars, costs, gate, oos_start) -> Check:
    res = run_backtest(bars, strategy, costs=costs.scaled(gate.cost_stress_mult), start=oos_start)
    e = _exp(res)
    ok = bool(np.isfinite(e) and e > 0)
    return Check("cost_stress", ok, f"costs x{gate.cost_stress_mult:g}: {e:+.3f}R avg out-of-sample")


def check_monte_carlo(strategy, bars, costs, gate) -> Check:
    r = run_backtest(bars, strategy, costs=costs).trades["r"].to_numpy(float)
    if len(r) < 20:
        return Check("monte_carlo", False, f"only {len(r)} trades")
    rng = np.random.default_rng(gate.seed)
    sims = rng.choice(r, size=(gate.mc_sims, len(r)), replace=True)
    dds = np.array([max_drawdown(s) for s in sims])
    finals = sims.sum(axis=1)
    p95 = float(np.percentile(dds, 95))
    p_loss = float((finals < 0).mean())
    ok = p95 <= gate.mc_max_dd_r_p95 and p_loss <= gate.mc_max_prob_loss
    fan = np.percentile(np.cumsum(sims, axis=1), [5, 25, 50, 75, 95], axis=0)
    return Check("monte_carlo", ok,
                 f"p95 drawdown {p95:.1f}R (limit {gate.mc_max_dd_r_p95:g}), P(loss) {p_loss:.1%}",
                 {"fan": fan.tolist()})


def check_last_month(strategy, bars, costs, gate) -> Check:
    """How the strategy did over the most recent `recent_days` calendar days."""
    if not len(bars):
        return Check("last_month", False, "no data")
    end = bars.index[-1]
    start = (end - pd.Timedelta(days=gate.recent_days)).date()
    res = run_backtest(bars, strategy, costs=costs, start=start)
    m = metrics(res.trades, res.n_days)
    ok = (m["trades"] >= gate.recent_min_trades and m["expectancy_r"] > gate.recent_min_expectancy_r
          and m["profit_factor"] >= gate.recent_min_profit_factor)
    t = res.trades
    curve = []
    if len(t):
        day = t["exit_time"].astype(str).str[:10]
        daily = t.groupby(day)["r"].sum().cumsum()
        curve = [[d, round(float(x), 3)] for d, x in daily.items()]
    why = (f"{m['trades']} trades {start}..{end.date()}, {m['expectancy_r']:+.3f}R avg, "
           f"PF {m['profit_factor']:.2f}, total {m['total_r']:+.2f}R")
    if m["trades"] < gate.recent_min_trades:
        why += f" (needs {gate.recent_min_trades}+ trades)"
    keep = ("trades", "expectancy_r", "total_r", "win_rate", "profit_factor", "max_dd_r")
    return Check("last_month", bool(ok), why,
                 {"start": str(start), "end": str(end.date()), "days": gate.recent_days,
                  "metrics": {k: round(float(m[k]), 4) for k in keep}, "curve": curve})


def validate(version: str, strategy: StrategyBase, bars: pd.DataFrame,
             costs: CostModel = CostModel(), gate: GateConfig = GateConfig(),
             parent: Optional[StrategyBase] = None) -> ValidationResult:
    is_end, oos_start = split_by_days(bars, gate.in_sample_frac)
    checks: List[Check] = []
    try:
        ok, why = lookahead_check(strategy, bars, cuts=gate.lookahead_cuts, seed=gate.seed)
    except Exception as e:  # a crash is a failure, not a pass
        ok, why = False, f"error: {e}"
    checks.append(Check("lookahead", ok, why))
    if not ok:
        return ValidationResult(version, False, checks, is_end, oos_start)
    recent = check_last_month(strategy, bars, costs, gate)

    checks.append(check_out_of_sample(strategy, bars, costs, gate, oos_start))
    checks.append(check_walk_forward(strategy, bars, costs, gate))
    checks.append(check_param_stability(strategy, bars, costs, gate, is_end))
    checks.append(check_cost_stress(strategy, bars, costs, gate, oos_start))
    checks.append(check_monte_carlo(strategy, bars, costs, gate))
    if parent is not None and gate.require_beats_parent:
        mine = checks[1].data["metrics"]["expectancy_r"]
        theirs = metrics(run_backtest(bars, parent, costs=costs, start=oos_start).trades)["expectancy_r"]
        checks.append(Check("beats_parent", mine >= theirs,
                            f"{mine:+.3f}R vs parent {theirs:+.3f}R out-of-sample"))
    return ValidationResult(version, all(c.passed for c in checks), checks, is_end, oos_start, recent)
