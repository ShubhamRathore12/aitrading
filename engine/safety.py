"""Mechanical checks on strategy code, run before any candidate is backtested.

1. static_check: AST whitelist. Strategy files may import only numpy, pandas, math
   and the engine's features / strategy_base modules; no file, network or process
   access, no dynamic code, no negative shifts (future data).
2. lookahead_check: recompute signals on history truncated at many cut points.
   A causal strategy gives the same signal for bar t whether or not later bars exist.

These reduce risk from model-written code but are not a sandbox. Run the research
loop on a machine with nothing sensitive on it.
"""
from __future__ import annotations

import ast
from typing import List, Tuple

import numpy as np
import pandas as pd

from .strategy_base import StrategyBase

ALLOWED_IMPORTS = {"numpy", "pandas", "math", "typing", "__future__",
                   "engine.features", "engine.strategy_base", "engine"}
ALLOWED_FROM_ENGINE = {"features", "strategy_base"}
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals",
                   "vars", "getattr", "setattr", "delattr", "input", "breakpoint", "exit", "quit",
                   "memoryview", "__builtins__"}
FORBIDDEN_ATTRS = {"read_csv", "read_parquet", "read_sql", "to_csv", "to_parquet", "to_sql",
                   "read_pickle", "to_pickle", "system", "popen", "remove", "unlink", "rmtree",
                   "__class__", "__subclasses__", "__globals__", "__code__", "__bases__", "__mro__"}


def _neg_const(node: ast.AST) -> bool:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, (int, float)) \
            and node.operand.value > 0
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and node.value < 0


def static_check(source: str) -> List[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        line = (e.text or "").rstrip()
        return [f"syntax error: {e.msg} at line {e.lineno}: {line!r}. Return plain Python source with "
                f"real line breaks, not escaped \\n sequences."]
    errors: List[str] = []
    has_strategy = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_IMPORTS:
                    errors.append(f"import not allowed: {a.name}")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if mod == "engine":
                bad = [a.name for a in node.names if a.name not in ALLOWED_FROM_ENGINE]
                if bad:
                    errors.append(f"from engine import {bad} not allowed")
            elif mod not in ALLOWED_IMPORTS or node.level:
                errors.append(f"import not allowed: from {'.' * node.level}{mod}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            errors.append(f"forbidden name: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            errors.append(f"forbidden attribute: .{node.attr}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "shift":
            args = list(node.args) + [k.value for k in node.keywords if k.arg in ("periods",)]
            if any(_neg_const(a) for a in args):
                errors.append("negative .shift() reads future bars")
        elif isinstance(node, ast.ClassDef) and node.name == "Strategy":
            has_strategy = True
    if not has_strategy:
        errors.append("file must define `class Strategy(StrategyBase)`")
    return sorted(set(errors))


def lookahead_check(strategy: StrategyBase, bars: pd.DataFrame, params=None,
                    cuts: int = 40, seed: int = 7) -> Tuple[bool, str]:
    full = strategy.compute(bars, params)
    n = len(bars)
    if n < 50:
        return True, "too few bars to test"
    rng = np.random.default_rng(seed)
    # bias cut points toward bars where the strategy actually fires
    fired = np.flatnonzero(full["signal"].to_numpy() != 0)
    pool = np.arange(30, n - 1)
    picks = set(rng.choice(pool, size=min(cuts // 2, len(pool)), replace=False).tolist())
    fired = fired[fired >= 30]
    if len(fired):
        picks |= set(rng.choice(fired, size=min(cuts - len(picks), len(fired)), replace=False).tolist())
    for c in sorted(picks):
        part = strategy.compute(bars.iloc[: c + 1], params)
        a, b = full.iloc[c], part.iloc[c]
        same_sig = int(a["signal"]) == int(b["signal"])
        same_exec = True
        if same_sig and int(a["signal"]) != 0:
            same_exec = bool(np.isclose(a["stop"], b["stop"]) and np.isclose(a["rr"], b["rr"]))
        if not (same_sig and same_exec):
            return False, (f"bar {bars.index[c]} signal={int(a['signal'])} with full history but "
                           f"{int(b['signal'])} when history stops there: uses future data")
    return True, f"identical signals at {len(picks)} truncation points"
