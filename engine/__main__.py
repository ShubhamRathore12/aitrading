"""Command line: python -m engine <command>

  fetch                       download / extend cached hourly data from yfinance
  backtest  VERSION           full-history backtest, trades saved to trade memory
  evaluate  VERSION           in-sample report with weak spots (what the agents see)
  validate  VERSION           run the independent gate and record the verdict
                              (also reports a "last 1 month" check; --days changes the window)
  month     [--days 30]       last-month results for every version, side by side
  research  [--from VERSION] [-n N]   run N self-improvement iterations with Claude
  paper start|run|promote VERSION
  status                      version tree
  demo                        run the non-LLM pipeline on synthetic data
  ui [--port 8050]            local dashboard in the browser (read-only)
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings

from . import data, memory, paper, registry
from .backtest import run_backtest
from .config import Settings
from .data import split_by_days
from .evaluate import format_report, report
from .strategy_base import load_strategy
from .validate import validate

warnings.filterwarnings("ignore", message=".*OpenSSL.*")


def _load_dotenv() -> None:
    """Read KEY=value lines from ./.env into the environment (existing env vars win)."""
    import os
    from .config import ROOT
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _bars(args, settings: Settings):
    if getattr(args, "csv", None):
        return data.load_csv(args.csv)
    return data.load(settings.symbol, settings.interval)


def _parent_of(version: str):
    p = registry.load()["versions"].get(version, {}).get("parent")
    return load_strategy(p) if p else None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m engine", description="Self-improving trading engine")
    ap.add_argument("--symbol", default=None, help="yfinance symbol (default ^NSEI)")
    ap.add_argument("--csv", default=None, help="use an OHLCV CSV instead of the yfinance cache")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--period", default="730d")
    for name in ("backtest", "evaluate"):
        sub.add_parser(name).add_argument("version")
    v = sub.add_parser("validate")
    v.add_argument("version")
    v.add_argument("--days", type=int, default=None, help="window for the last-month check (default 30)")
    mo = sub.add_parser("month")
    mo.add_argument("--days", type=int, default=None)
    r = sub.add_parser("research")
    r.add_argument("--from", dest="parent", default=None)
    r.add_argument("-n", "--iterations", type=int, default=1)
    p = sub.add_parser("paper")
    p.add_argument("action", choices=["start", "run", "promote"])
    p.add_argument("version")
    sub.add_parser("status")
    sub.add_parser("demo")
    u = sub.add_parser("ui")
    u.add_argument("--port", type=int, default=8050)
    u.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)

    settings = Settings()
    if args.symbol:
        settings.symbol = args.symbol
    if getattr(args, "days", None):
        from dataclasses import replace
        settings.gate = replace(settings.gate, recent_days=max(5, args.days))

    if args.cmd == "fetch":
        bars = data.fetch(settings.symbol, settings.interval, args.period)
        print(f"{settings.symbol}: {len(bars)} bars, {bars['date'].nunique()} sessions, "
              f"{bars.index[0]} -> {bars.index[-1]}")
        return 0

    if args.cmd == "status":
        print(registry.tree() or "no strategies yet")
        return 0

    if args.cmd == "ui":
        from .ui import serve
        return serve(settings, args.port, not args.no_browser)

    if args.cmd == "demo":
        from .demo import run_demo
        return run_demo()

    bars = _bars(args, settings)

    if args.cmd == "backtest":
        s = load_strategy(args.version)
        res = run_backtest(bars, s, costs=settings.costs, symbol=settings.symbol)
        rep = report(res.trades, res.n_days)
        memory.save_run(f"backtest:{args.version}", res.trades, args.version, "backtest",
                        settings.symbol, res.start, res.end, res.params, rep["metrics"])
        print(format_report(rep, f"{args.version} full history {res.start} -> {res.end}"))
        print(f"\n{len(res.trades)} trades saved to data/trades.db (run_id backtest:{args.version})")
        return 0

    if args.cmd == "evaluate":
        s = load_strategy(args.version)
        is_end, _ = split_by_days(bars, settings.gate.in_sample_frac)
        res = run_backtest(bars, s, costs=settings.costs, end=is_end, symbol=settings.symbol)
        rep = report(res.trades, res.n_days)
        print(format_report(rep, f"{args.version} in-sample (to {is_end})"))
        print("\nMAE/MFE:", json.dumps(rep["mae_mfe"], default=str))
        return 0

    if args.cmd == "month":
        from .validate import check_last_month
        names = sorted(registry.load()["versions"], key=lambda n: (n.rsplit("_v", 1)[0], int(n.rsplit("_v", 1)[-1]) if n.rsplit("_v", 1)[-1].isdigit() else 0))
        print(f"Last {settings.gate.recent_days} days (pass = {settings.gate.recent_min_trades}+ trades, "
              f"avg > {settings.gate.recent_min_expectancy_r:g}R, PF >= {settings.gate.recent_min_profit_factor:g})")
        for n in names:
            c = check_last_month(load_strategy(n), bars, settings.costs, settings.gate)
            print(f"  {'PASS' if c.passed else 'FAIL'}  {n:<14} {c.detail}")
        return 0

    if args.cmd == "validate":
        s = load_strategy(args.version)
        result = validate(args.version, s, bars, settings.costs, settings.gate, _parent_of(args.version))
        print(result.format())
        cur = registry.get(args.version)["status"]
        new = cur if cur in ("paper", "live_ready") and result.approved else \
            ("approved" if result.approved else "rejected")
        registry.update(args.version, status=new, validation={**result.summary(), "failed": result.failed()})
        return 0 if result.approved else 1

    if args.cmd == "research":
        from .agents import AgentError, make_agents
        from .research import run_loop
        try:
            agents = make_agents()
        except AgentError as e:
            print(f"{e}\n  Free Groq key: https://console.groq.com/keys\n"
                  "  Anthropic key: https://console.anthropic.com/settings/keys")
            return 2
        parent = args.parent or registry.best_active("orb_nifty") or "orb_nifty_v1"
        results = run_loop(parent, bars, settings, args.iterations, agents=agents)
        print("\nSummary:")
        for x in results:
            print(f"  {x.version or '-'}: {x.status} - {x.message}")
        print("\n" + registry.tree())
        return 0

    if args.cmd == "paper":
        try:
            if args.action == "start":
                e = paper.start(args.version)
                print(f"{args.version} paper trading from {e['paper_start']}")
            elif args.action == "run":
                out = paper.run(args.version, bars, settings)
                print(json.dumps(out, indent=2, default=str))
            else:
                paper.promote(args.version, settings)
                print(f"{args.version} marked live_ready. No broker is connected; see README.")
        except PermissionError as e:
            print(f"refused: {e}")
            return 2
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
