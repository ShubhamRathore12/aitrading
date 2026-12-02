"""Local read-only dashboard: python -m engine ui  ->  http://127.0.0.1:8050

Shows every strategy version with its gate verdict, the AI's diagnosis / hypothesis /
review, the code diff against its parent, and a full-history backtest (equity curve
split at the in-sample / out-of-sample date, metrics, trades).

The Run buttons start the same CLI commands as subprocesses (one job at a time) and
stream their output to the page. POSTs need a per-launch token that only the page
served by this process knows, so other websites can't trigger runs on localhost.
"""
from __future__ import annotations

import difflib
import json
import math
import sqlite3
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import pandas as pd

from . import data, registry
from .backtest import run_backtest
from .config import DB_PATH, RESEARCH_DIR, ROOT, Settings
from .data import split_by_days
from .evaluate import metrics
from .strategy_base import load_strategy, strategy_path

_cache: dict = {}
_lock = threading.Lock()
TOKEN = secrets.token_urlsafe(16)

# action -> list of CLI argument lists run in order; "{v}" is the selected version
ACTIONS = {
    "check": [["fetch"], ["backtest", "{v}"], ["validate", "{v}"]],
    "fetch": [["fetch"]],
    "validate": [["validate", "{v}"]],
    "research": [["research", "-n", "1"]],
    "paper_start": [["paper", "start", "{v}"]],
    "paper_run": [["fetch"], ["paper", "run", "{v}"]],
}

# which pipeline stage a line of CLI output belongs to (drives the live diagram)
STAGE_MARKERS = [
    ("$ python -m engine fetch", "data"), ("$ python -m engine backtest", "backtest"),
    ("trades saved to data/trades.db", "memory"), ("$ python -m engine research", "evaluate"),
    ("[diagnose]", "ai:diagnose"), ("[hypothesize]", "ai:hypothesize"), ("[code]", "ai:code"),
    ("[review]", "ai:review"), ("[validate]", "validate"), ("$ python -m engine validate", "validate"),
    ("FINAL STATUS", "decision"), ("$ python -m engine paper", "paper"),
]
_job: dict = {"id": 0, "action": None, "running": False, "lines": [], "rc": None,
              "started": None, "ended": None, "stages": []}


def _track(line: str) -> None:
    for marker, stage in STAGE_MARKERS:
        if marker in line and (not _job["stages"] or _job["stages"][-1] != stage):
            _job["stages"].append(stage)
            if stage == "decision":
                _job["verdict"] = "approved" if "APPROVED" in line else "rejected"
            return
_job_lock = threading.Lock()


def _start_job(action: str, version: str, symbol_args) -> dict:
    with _job_lock:
        if _job["running"]:
            raise RuntimeError(f"a job is already running ({_job['action']})")
        steps = [[a.replace("{v}", version) for a in step] for step in ACTIONS[action]]
        _job.update(id=_job["id"] + 1, action=action, running=True, lines=[], rc=None,
                    started=time.time(), ended=None, stages=[], verdict=None, version=version)
        job_id = _job["id"]

    def work():
        rc = 0
        for step in steps:
            cmd = [sys.executable, "-u", "-W", "ignore", "-m", "engine", *symbol_args, *step]
            _job["lines"].append(f"$ python -m engine {' '.join(step)}")
            _track(_job["lines"][-1])
            try:
                proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, bufsize=1)
                for line in proc.stdout:
                    _job["lines"].append(line.rstrip("\n"))
                    _track(_job["lines"][-1])
                    del _job["lines"][:-2000]
                rc = proc.wait()
            except Exception as e:
                _job["lines"].append(f"failed to start: {e}")
                rc = 1
            # validate exits 1 for a rejected strategy: that is a result, not an error
            if rc and not (step[0] == "validate" and rc == 1):
                _job["lines"].append(f"(stopped: exit code {rc})")
                break
            rc = 0
            _job["lines"].append("")
        with _lock:
            _cache.clear()
        with _job_lock:
            if _job["id"] == job_id:
                _job.update(running=False, rc=rc, ended=time.time())

    threading.Thread(target=work, daemon=True).start()
    return _job_status()


def _job_status(since: int = 0) -> dict:
    return {"id": _job["id"], "action": _job["action"], "running": _job["running"], "rc": _job["rc"],
            "elapsed": round((_job["ended"] or time.time()) - _job["started"], 1) if _job["started"] else 0,
            "total": len(_job["lines"]), "lines": _job["lines"][since:],
            "stages": _job["stages"], "verdict": _job.get("verdict"), "version": _job.get("version")}


def _latest_ticket():
    files = sorted(RESEARCH_DIR.glob("*.json"), key=lambda f: (f.stem.rsplit("_v", 1)[0], _vnum(f.stem)))
    if not files:
        return None, {}
    return files[-1].stem, json.loads(files[-1].read_text())


def _overview(settings: Settings) -> dict:
    reg = registry.load()["versions"]
    out: dict = {"symbol": settings.symbol}
    try:
        bars = data.load(settings.symbol, settings.interval)
        is_end, _ = split_by_days(bars, settings.gate.in_sample_frac)
        out["data"] = {"bars": len(bars), "sessions": int(bars["date"].nunique()),
                       "first": str(bars.index[0])[:10], "last": str(bars.index[-1])[:16], "is_end": str(is_end)}
    except Exception as e:
        out["data"] = {"error": str(e)}
    if DB_PATH.exists():
        with sqlite3.connect(DB_PATH) as db:
            n = db.execute("select count(*) from trades").fetchone()[0]
            row = db.execute("select run_id, strategy, summary from runs order by created desc limit 1").fetchone()
        last = None
        if row:
            summ = json.loads(row[2] or "{}")
            last = {"run_id": row[0], "strategy": row[1], "trades": summ.get("trades"),
                    "expectancy_r": summ.get("expectancy_r"), "win_rate": summ.get("win_rate")}
        out["memory"] = {"trades": n, "last_run": last}
    tv, tk = _latest_ticket()
    if tk:
        review = next((a.get("output") for a in reversed(tk.get("agent_log", [])) if a.get("role") == "review"), None)
        out["research"] = {"version": tv, "parent": tk.get("parent"), "outcome": tk.get("outcome"),
                           "weaknesses": (tk.get("report") or {}).get("weaknesses", [])[:3],
                           "diagnosis": tk.get("diagnosis"), "hypothesis": tk.get("hypothesis"), "review": review,
                           "models": sorted({a.get("model") for a in tk.get("agent_log", []) if a.get("model")})}
    validated = [(v, e) for v, e in reg.items() if e.get("validation")]
    if validated:
        v, e = max(validated, key=lambda kv: kv[1].get("updated") or kv[1].get("created") or "")
        out["validation"] = {"version": v, **e["validation"]}
    counts: dict = {}
    for e in reg.values():
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    out["counts"] = counts
    out["paper"] = [{"version": v, "status": e["status"], "since": e.get("paper_start")}
                    for v, e in reg.items() if e["status"] in ("paper", "live_ready")]
    out["approved"] = [v for v, e in reg.items() if e["status"] == "approved"]
    out["next_parent"] = registry.best_active("orb_nifty") or "orb_nifty_v1"
    return _clean(out)


def _clean(x):
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


def _vnum(v: str) -> int:
    tail = v.rsplit("_v", 1)[-1]
    return int(tail) if tail.isdigit() else 0


def _versions(settings: Settings):
    reg = registry.load()["versions"]
    out = []
    for name, e in sorted(reg.items(), key=lambda kv: (kv[0].rsplit("_v", 1)[0], _vnum(kv[0]))):
        v = e.get("validation") or {}
        out.append({"version": name, "parent": e.get("parent"), "status": e.get("status"),
                    "created": e.get("created"),
                    "title": (e.get("hypothesis") or {}).get("title") or ("baseline" if not e.get("parent") else ""),
                    "failed": v.get("failed", []), "checks": v.get("checks", [])})
    return out


def _detail(version: str, settings: Settings):
    cache = data._cache_path(settings.symbol, settings.interval)
    key = (version, cache.stat().st_mtime if cache.exists() else 0,
           strategy_path(version).stat().st_mtime)
    with _lock:
        if key in _cache:
            return _cache[key]
    bars = data.load(settings.symbol, settings.interval)
    is_end, _ = split_by_days(bars, settings.gate.in_sample_frac)
    res = run_backtest(bars, load_strategy(version), costs=settings.costs, symbol=settings.symbol)
    t = res.trades
    is_mask = pd.to_datetime(t["entry_time"]).dt.strftime("%Y-%m-%d") <= str(is_end) if len(t) else []
    curve = []
    cum = 0.0
    for _, row in t.iterrows():
        cum += float(row["r"])
        curve.append({"t": str(row["exit_time"])[:16], "r": round(cum, 3)})
    entry = registry.get(version)
    parent = entry.get("parent")
    src = strategy_path(version).read_text()
    diff = ""
    if parent:
        diff = "".join(difflib.unified_diff(strategy_path(parent).read_text().splitlines(True),
                                            src.splitlines(True), f"{parent}.py", f"{version}.py"))
    ticket = {}
    tp = RESEARCH_DIR / f"{version}.json"
    if tp.exists():
        tk = json.loads(tp.read_text())
        review = next((a.get("output") for a in reversed(tk.get("agent_log", []))
                       if a.get("role") == "review"), None)
        ticket = {"diagnosis": tk.get("diagnosis"), "hypothesis": tk.get("hypothesis"),
                  "review": review, "outcome": tk.get("outcome"),
                  "models": sorted({a.get("model") for a in tk.get("agent_log", []) if a.get("model")})}
    cols = ["entry_time", "direction", "entry_price", "exit_price", "exit_reason", "regime", "r", "mae_r", "mfe_r"]
    trades = [{c: (str(r[c])[:16].replace("T", " ") if "time" in c else (round(r[c], 3) if isinstance(r[c], float) else r[c]))
               for c in cols} for _, r in t.tail(300).iloc[::-1].iterrows()]
    out = _clean({
        "version": version, "status": entry.get("status"), "parent": parent,
        "symbol": settings.symbol, "start": str(res.start), "end": str(res.end), "is_end": str(is_end),
        "metrics_all": metrics(t, res.n_days),
        "metrics_is": metrics(t[is_mask], 0) if len(t) else {},
        "metrics_oos": metrics(t[~is_mask], 0) if len(t) else {},
        "params": res.params, "curve": curve, "trades": trades,
        "validation": entry.get("validation"), "ticket": ticket, "diff": diff, "source": src,
    })
    with _lock:
        _cache[key] = out
    return out


class _Handler(BaseHTTPRequestHandler):
    settings = Settings()

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path == "/":
                return self._send(200, PAGE_PATH.read_text().replace("__TOKEN__", TOKEN), "text/html")
            if path == "/api/overview":
                return self._send(200, json.dumps(_overview(self.settings), default=str))
            if path == "/api/job":
                q = urlparse(self.path).query
                since = int(q.split("since=")[1].split("&")[0]) if "since=" in q else 0
                return self._send(200, json.dumps(_job_status(since)))
            if path == "/api/versions":
                return self._send(200, json.dumps(_versions(self.settings)))
            if path.startswith("/api/version/"):
                v = unquote(path.rsplit("/", 1)[1])
                if v not in registry.load()["versions"]:
                    return self._send(404, json.dumps({"error": f"unknown version {v}"}))
                return self._send(200, json.dumps(_detail(v, self.settings), default=str))
            return self._send(404, json.dumps({"error": "not found"}))
        except Exception as e:  # show the error in the page instead of a dead connection
            return self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}))

    def do_POST(self):
        if urlparse(self.path).path != "/api/run":
            return self._send(404, json.dumps({"error": "not found"}))
        if not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self._send(403, json.dumps({"error": "missing token: reload the dashboard"}))
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            action, version = body.get("action"), body.get("version") or ""
            if action not in ACTIONS:
                return self._send(400, json.dumps({"error": f"unknown action {action}"}))
            if any("{v}" in a for step in ACTIONS[action] for a in step) and \
                    version not in registry.load()["versions"]:
                return self._send(400, json.dumps({"error": f"unknown version {version!r}"}))
            sym = [] if self.settings.symbol == Settings().symbol else ["--symbol", self.settings.symbol]
            return self._send(200, json.dumps(_start_job(action, version, sym)))
        except RuntimeError as e:
            return self._send(409, json.dumps({"error": str(e)}))
        except Exception as e:
            return self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}))


def serve(settings: Settings, port: int = 8050, open_browser: bool = True) -> int:
    _Handler.settings = settings
    srv = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"Dashboard: {url}   (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


PAGE_PATH = Path(__file__).with_name("ui_page.html")
