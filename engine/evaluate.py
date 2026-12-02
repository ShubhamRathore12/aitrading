"""Evaluator: performance, risk and robustness scores plus automatic weakness diagnosis.

Everything is in R (multiples of initial risk), so results compare across
instruments and stop sizes.
"""
from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

SEGMENT_FIELDS = ["session", "regime", "direction", "weekday", "exit_reason", "tags"]


def max_drawdown(r: np.ndarray) -> float:
    if len(r) == 0:
        return 0.0
    eq = np.concatenate([[0.0], np.cumsum(r)])
    return float(np.max(np.maximum.accumulate(eq) - eq))


def longest_losing_streak(r: np.ndarray) -> int:
    best = cur = 0
    for x in r:
        cur = cur + 1 if x <= 0 else 0
        best = max(best, cur)
    return best


def metrics(trades: pd.DataFrame, n_days: int = 0) -> Dict[str, float]:
    r = trades["r"].to_numpy(float) if len(trades) else np.array([])
    n = len(r)
    if n == 0:
        return {"trades": 0, "expectancy_r": 0.0, "total_r": 0.0, "win_rate": 0.0,
                "profit_factor": 0.0, "sharpe": 0.0, "max_dd_r": 0.0, "longest_losing_streak": 0,
                "cvar5_r": 0.0, "avg_mae_r": 0.0, "avg_mfe_r": 0.0, "exposure": 0.0,
                "net_pts": 0.0, "cost_pts": 0.0}
    wins, losses = r[r > 0], r[r <= 0]
    pf = wins.sum() / abs(losses.sum()) if losses.sum() != 0 else float("inf")
    daily = trades.assign(d=trades["exit_time"].str[:10]).groupby("d")["r"].sum()
    days = max(n_days, len(daily))
    daily_full = np.concatenate([daily.to_numpy(float), np.zeros(max(0, days - len(daily)))])
    sd = daily_full.std(ddof=1) if len(daily_full) > 1 else 0.0
    sharpe = float(daily_full.mean() / sd * np.sqrt(252)) if sd > 0 else 0.0
    tail = np.sort(r)[: max(1, int(np.ceil(0.05 * n)))]
    return {
        "trades": n,
        "expectancy_r": float(r.mean()),
        "total_r": float(r.sum()),
        "win_rate": float(len(wins) / n),
        "profit_factor": float(min(pf, 99.0)),
        "sharpe": sharpe,
        "max_dd_r": max_drawdown(r),
        "longest_losing_streak": longest_losing_streak(r),
        "cvar5_r": float(tail.mean()),
        "avg_mae_r": float(trades["mae_r"].mean()),
        "avg_mfe_r": float(trades["mfe_r"].mean()),
        "exposure": float(len(daily) / days) if days else 0.0,
        "net_pts": float(trades["pnl_pts"].sum()),
        "cost_pts": float(trades["cost_pts"].sum()),
    }


def segments(trades: pd.DataFrame, min_trades: int = 8) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if trades.empty:
        return out
    for field in SEGMENT_FIELDS:
        col = trades[field].fillna("")
        if field == "tags":
            col = col.replace("", "no_tag").str.split(",")
            exploded = trades.assign(_seg=col).explode("_seg")
        else:
            exploded = trades.assign(_seg=col.astype(str))
        for val, g in exploded.groupby("_seg"):
            if len(g) < min_trades:
                continue
            out.append({"field": field, "value": str(val), "trades": int(len(g)),
                        "expectancy_r": float(g["r"].mean()), "total_r": float(g["r"].sum()),
                        "win_rate": float((g["r"] > 0).mean()),
                        "avg_mae_r": float(g["mae_r"].mean()),
                        "avg_mfe_r": float(g["mfe_r"].mean())})
    return out


def weaknesses(trades: pd.DataFrame, top: int = 5, min_trades: int = 8) -> List[Dict[str, Any]]:
    """Segments that lose money and drag the total, worst first."""
    if trades.empty:
        return []
    overall = trades["r"].mean()
    segs = [s for s in segments(trades, min_trades) if s["field"] != "exit_reason"]
    bad = [s for s in segs if s["total_r"] < 0 and s["expectancy_r"] < overall]
    bad.sort(key=lambda s: s["total_r"])
    return bad[:top]


def mae_mfe_summary(trades: pd.DataFrame) -> Dict[str, Any]:
    """How far losers went in your favour first and how deep winners went against you."""
    if trades.empty:
        return {}
    losers, winners = trades[trades["r"] <= 0], trades[trades["r"] > 0]
    return {
        "losers_avg_mfe_r": float(losers["mfe_r"].mean()) if len(losers) else 0.0,
        "losers_reaching_1r_mfe": float((losers["mfe_r"] >= 1.0).mean()) if len(losers) else 0.0,
        "winners_avg_mae_r": float(winners["mae_r"].mean()) if len(winners) else 0.0,
        "r_histogram": np.histogram(trades["r"].clip(-2, 4), bins=12, range=(-2, 4))[0].tolist(),
    }


def report(trades: pd.DataFrame, n_days: int = 0) -> Dict[str, Any]:
    return {"metrics": metrics(trades, n_days), "weaknesses": weaknesses(trades),
            "segments": segments(trades), "mae_mfe": mae_mfe_summary(trades)}


def format_report(rep: Dict[str, Any], title: str = "") -> str:
    m = rep["metrics"]
    lines = [f"== {title} ==" if title else "",
             f"Trades {m['trades']}  |  Expectancy {m['expectancy_r']:+.3f}R  |  Total {m['total_r']:+.1f}R"
             f"  |  Win {m['win_rate']:.0%}  |  PF {m['profit_factor']:.2f}  |  Sharpe {m['sharpe']:.2f}",
             f"Max DD {m['max_dd_r']:.1f}R  |  Losing streak {m['longest_losing_streak']}  |  "
             f"CVaR5 {m['cvar5_r']:+.2f}R  |  Avg MAE {m['avg_mae_r']:+.2f}R  |  Avg MFE {m['avg_mfe_r']:+.2f}R"]
    if rep.get("weaknesses"):
        lines.append("Weak spots:")
        for w in rep["weaknesses"]:
            lines.append(f"  - {w['field']}={w['value']}: {w['trades']} trades, "
                         f"{w['expectancy_r']:+.3f}R avg, {w['total_r']:+.1f}R total")
    return "\n".join(x for x in lines if x)
