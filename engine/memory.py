"""Trade memory: every trade, every field, in SQLite.

Rows are keyed by run_id so a backtest, a validation run and paper trading never
overwrite each other. `learning_set()` turns stored trades into features -> labels
for later analysis or models.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from .config import DB_PATH, ensure_dirs


def _conn(path: Path = DB_PATH) -> sqlite3.Connection:
    ensure_dirs()
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY, created TEXT, strategy TEXT, mode TEXT,
        symbol TEXT, start TEXT, end TEXT, params TEXT, summary TEXT)""")
    return con


def save_run(run_id: str, trades: pd.DataFrame, strategy: str, mode: str, symbol: str,
             start: Any, end: Any, params: Dict[str, Any], summary: Optional[Dict[str, Any]] = None,
             path: Path = DB_PATH) -> None:
    con = _conn(path)
    try:
        con.execute("DELETE FROM runs WHERE run_id = ?", (run_id,))
        con.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)", (
            run_id, datetime.now(timezone.utc).isoformat(), strategy, mode, symbol,
            str(start), str(end), json.dumps(params, default=str),
            json.dumps(summary or {}, default=str)))
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "trades" in tables:
            con.execute("DELETE FROM trades WHERE run_id = ?", (run_id,))
        if len(trades):
            t = trades.copy()
            t.insert(0, "run_id", run_id)
            t.to_sql("trades", con, if_exists="append", index=False)
        con.commit()
    finally:
        con.close()


def load_trades(run_id: Optional[str] = None, strategy: Optional[str] = None,
                mode: Optional[str] = None, path: Path = DB_PATH) -> pd.DataFrame:
    con = _conn(path)
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "trades" not in tables:
            return pd.DataFrame()
        q, args = "SELECT * FROM trades WHERE 1=1", []
        for col, val in (("run_id", run_id), ("strategy", strategy), ("mode", mode)):
            if val is not None:
                q += f" AND {col} = ?"
                args.append(val)
        return pd.read_sql_query(q, con, params=args)
    finally:
        con.close()


def learning_set(trades: pd.DataFrame) -> pd.DataFrame:
    """Features known at entry -> outcome labels. Only entry-time fields go in X."""
    if trades.empty:
        return trades
    x = pd.DataFrame({
        "direction": trades["direction"], "session": trades["session"],
        "regime": trades["regime"], "weekday": trades["weekday"],
        "risk_pts": trades["risk_pts"], "entry_reason": trades["entry_reason"],
        "gap_up": trades["tags"].str.contains("gap_up"),
        "gap_down": trades["tags"].str.contains("gap_down"),
    })
    x["label_win"] = (trades["r"] > 0).astype(int)
    x["label_r"] = trades["r"]
    x["label_mfe_r"] = trades["mfe_r"]
    x["label_mae_r"] = trades["mae_r"]
    return x
