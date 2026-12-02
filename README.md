# Self-improving trading engine (NSE, paper only)

A research loop that logs every trade, finds weak spots, asks Claude for one
testable change, and lets an independent code-only gate decide whether that change
is approved. Live trading is not connected; approved versions go to paper trading.

```
data (yfinance NIFTY 1h) -> strategy -> backtest (costs, slippage, MAE/MFE) -> trade memory (SQLite)
      -> evaluate (in-sample only) -> agents: diagnose -> hypothesize -> code -> review
      -> safety: AST whitelist + truncation look-ahead test
      -> gate: OOS, walk-forward, param stability, costs x2, Monte Carlo, beats parent
      -> registry (approved / rejected) -> paper start / run -> promote (human)
```

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                # then add GROQ_API_KEY (free) or ANTHROPIC_API_KEY; only `research` needs one
.venv/bin/python -m engine fetch    # ~2-3 years of hourly ^NSEI bars, cached in data/raw
```

## Dashboard (React + 3D)

```bash
cd web && npm install && npm run build && cd ..   # once, and after UI changes
.venv/bin/python -m engine ui                      # http://127.0.0.1:8050
```

The Python server serves the built React app from `web/dist` plus the JSON API, and runs jobs
(Run & check, AI research, validate, paper) when you press the buttons. To work on the UI with
live reload, keep `python -m engine ui --no-browser` running and start `cd web && npm run dev`
(http://localhost:5173, API calls are proxied). Without a build, `ui` falls back to the simple
page, which is also always available at `/classic`.

## Commands

| Command | What it does |
|---|---|
| `python -m engine backtest orb_nifty_v1` | Full-history backtest; trades saved to `data/trades.db` |
| `python -m engine evaluate orb_nifty_v1` | In-sample report with weak spots (all the agents ever see) |
| `python -m engine validate orb_nifty_v1` | Run the gate, record APPROVED / REJECTED, plus a "last 1 month" result (`--days 60` to change the window) |
| `python -m engine month` | Last-month results for every version side by side. Pass = 10+ trades, positive average, profit factor ≥ 1.1. Informational: it does not approve a version on its own |
| `python -m engine research -n 3` | 3 improvement iterations with Claude (each one costs API usage) |
| `python -m engine status` | Version tree with verdicts and failed checks |
| `python -m engine paper start|run|promote VERSION` | Paper trading for approved versions |
| `python -m engine ui` | Dashboard at http://127.0.0.1:8050: versions, gate checks, equity curve, AI reasoning, code diff, trades; buttons to fetch, validate, run & check, and run an AI research round |
| `python -m engine demo` | Offline run on synthetic data |
| `python -m pytest -q tests` | Tests (no network, no API) |

Use `--symbol ^NSEBANK` or `--csv file.csv` for other instruments or your own data.

## Why the AI can't grade its own work

* Agents see only the first 60% of history. Out-of-sample results are never shown to them;
  they only learn which gate checks a past idea failed.
* Thresholds live in `engine/config.py` (`GateConfig`). Strategy files can't import it.
* Every candidate is re-run on history cut off at 40+ points; any signal that changes
  when future bars are removed means look-ahead, and the candidate is rejected.
* The reviewer agent is a separate call that never sees the coder's reasoning.

## Files

* `strategies/<family>_vN.py`: one file per version. `orb_nifty_v1` is the hand-written baseline.
* `data/registry.json`: lineage, hypothesis, verdict and status of every version.
* `data/research/<version>.json`: research ticket (report, diagnosis, hypothesis, agent log, verdict).
* `data/trades.db`: trade memory (`trades`, `runs` tables), one row per trade with
  session, regime, entry reason, slippage, costs, R, MAE/MFE, exit reason, tags.

## Known limits

* Hourly index data: no bid/ask. Costs are modelled as bps per side plus fixed slippage
  (`CostModel`); tune them for the contract you actually trade.
* Repeatedly testing ideas against the same out-of-sample period slowly leaks it. Keep
  fetching new data and re-validate approved versions on sessions after their approval.
* Strategy code written by the model is executed in-process. The AST whitelist and
  reviewer reduce the risk but are not a sandbox.
* No broker integration. `live_ready` is only a status.

Educational only. Not financial advice.
