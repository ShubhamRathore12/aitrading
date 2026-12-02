#!/bin/bash
# Full pipeline: ./run.sh            (no AI)
#                ./run.sh research   (also 1 AI improvement round, needs a key in .env)
cd "$(dirname "$0")"
PY=.venv/bin/python
step() { echo; echo "================ $* ================"; $PY -W ignore -m engine "$@"; }
step fetch
step backtest orb_nifty_v1
step evaluate orb_nifty_v1
step validate orb_nifty_v1
[ "$1" = "research" ] && step research -n 1
step status
echo; echo "================ latest trades ================"
sqlite3 -header -column data/trades.db "select substr(entry_time,1,16) entry, direction, round(entry_price,1) entry_px, round(exit_price,1) exit_px, exit_reason, round(r,2) r from trades where run_id='backtest:orb_nifty_v1' order by entry_time desc limit 10"
