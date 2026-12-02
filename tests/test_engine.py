from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from engine import agents as A
from engine import config, registry, research, strategy_base
from engine.backtest import run_backtest
from engine.config import CostModel, GateConfig, Settings
from engine.data import normalize, synthetic
from engine.safety import lookahead_check, static_check
from engine.strategy_base import StrategyBase, empty_signals, load_strategy
from engine.validate import validate

ZERO = CostModel(cost_bps_per_side=0.0, slippage_pts=0.0, spread_pts=0.0)


def make_day(day: str, ohlc):
    t0 = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15)
    idx = [t0 + pd.Timedelta(hours=i) for i in range(len(ohlc))]
    df = pd.DataFrame(ohlc, columns=["open", "high", "low", "close"], index=idx)
    df["volume"] = 0.0
    return normalize(df)


class LongAtBar0(StrategyBase):
    default_params = {"stop": 95.0, "rr": 2.0}

    def generate(self, bars, p):
        out = empty_signals(bars)
        out.iloc[0, out.columns.get_loc("signal")] = 1
        out.iloc[0, out.columns.get_loc("stop")] = p["stop"]
        out.iloc[0, out.columns.get_loc("rr")] = p["rr"]
        return out


def test_target_hit():
    bars = make_day("2024-01-02", [(100, 101, 99, 100), (100, 111, 99, 110), (110, 112, 109, 111)])
    t = run_backtest(bars, LongAtBar0(), costs=ZERO).trades
    assert len(t) == 1
    assert t.iloc[0]["exit_reason"] == "target"
    assert t.iloc[0]["r"] == pytest.approx(2.0)


def test_stop_beats_target_in_same_bar_and_gap_fill():
    bars = make_day("2024-01-02", [(100, 101, 99, 100), (100, 115, 90, 100)])
    t = run_backtest(bars, LongAtBar0(), costs=ZERO).trades
    assert t.iloc[0]["exit_reason"] == "stop" and t.iloc[0]["r"] == pytest.approx(-1.0)
    gap = make_day("2024-01-02", [(100, 101, 99, 100), (100, 101, 99, 100), (90, 91, 88, 89)])
    t = run_backtest(gap, LongAtBar0(), costs=ZERO).trades
    assert t.iloc[0]["exit_price"] == pytest.approx(90.0)  # filled at the gap open, not the stop
    assert t.iloc[0]["r"] == pytest.approx(-2.0)


def test_eod_exit_and_costs():
    rows = [(100, 101, 99, 100)] * 6 + [(100, 102, 99, 101)]
    bars = make_day("2024-01-02", rows)
    c = CostModel(cost_bps_per_side=10.0, slippage_pts=0.5)
    t = run_backtest(bars, LongAtBar0(), costs=c).trades.iloc[0]
    assert t["exit_reason"] == "eod"
    assert t["entry_price"] == pytest.approx(100.5)
    assert t["exit_price"] == pytest.approx(100.5)
    assert t["pnl_pts"] == pytest.approx(-(100.5 + 100.5) * 10 / 1e4)


def test_static_check_blocks_dangerous_code():
    assert static_check("import os\nclass Strategy: pass") == ["import not allowed: os"]
    errs = static_check("import pandas as pd\nclass Strategy:\n  def g(s,b): return b.close.shift(-1)")
    assert any("negative .shift()" in e for e in errs)
    assert any("forbidden name: open" in e for e in static_check("class Strategy:\n  x = open('f')"))
    assert static_check(load_strategy_path_source()) == []


def load_strategy_path_source():
    return (config.STRATEGY_DIR / "orb_nifty_v1.py").read_text()


class Cheater(StrategyBase):
    """Goes long when the NEXT bar closes higher: pure look-ahead."""

    def generate(self, bars, p):
        out = empty_signals(bars)
        nxt = bars["close"].shift(-1) > bars["close"]
        out.loc[nxt, "signal"] = 1
        out.loc[nxt, "stop"] = bars["low"] - 50
        return out


def test_lookahead_detected_and_baseline_clean():
    bars = synthetic(days=60, seed=3)
    ok, why = lookahead_check(Cheater(), bars)
    assert not ok and "future" in why
    ok, _ = lookahead_check(load_strategy("orb_nifty_v1"), bars)
    assert ok


def test_gate_rejects_random_walk():
    bars = synthetic(days=400, seed=5)
    res = validate("orb_nifty_v1", load_strategy("orb_nifty_v1"), bars)
    assert not res.approved
    assert {c.name for c in res.checks} >= {"lookahead", "out_of_sample", "walk_forward",
                                             "param_stability", "cost_stress", "monte_carlo"}


def test_gate_rejects_cheater_at_lookahead():
    bars = synthetic(days=200, seed=5)
    res = validate("cheater", Cheater(), bars)
    assert not res.approved and res.failed() == ["lookahead"]


# ---------- research loop with stand-in agents (no API calls) ----------

class FakeAgents(A.ResearchAgents):
    def __init__(self, code_attempts):
        self.client, self.model, self.log = None, "fake", []
        self.attempts = list(code_attempts)
        self.reviews = 0

    def diagnose(self, report, parent_source):
        w = A.Weakness(segment="regime=low_vol", symptom="losses", likely_cause="false breaks", evidence=[])
        return A.Diagnosis(summary="s", primary=w, secondary=[])

    def hypothesize(self, diagnosis, parent_source, tried):
        return A.Hypothesis(title="ATR filter", issue="i", change="skip low ATR days", rationale="r",
                            expected_effect="e", overfit_risk="low")

    def code(self, hypothesis, parent_source, feedback=None):
        return A.CodeChange(source=self.attempts.pop(0), summary="x")

    def review(self, hypothesis, parent_source, new_source):
        self.reviews += 1
        return A.Review(approved=True, lookahead_risk=False, implements_hypothesis=True,
                        one_change_only=True, issues=[])


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    sdir, rdir = tmp_path / "strategies", tmp_path / "research"
    sdir.mkdir()
    (sdir / "orb_nifty_v1.py").write_text(load_strategy_path_source())
    for mod in (config, registry, strategy_base):
        monkeypatch.setattr(mod, "STRATEGY_DIR", sdir, raising=False)
    monkeypatch.setattr(config, "RESEARCH_DIR", rdir)
    monkeypatch.setattr(research, "RESEARCH_DIR", rdir)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(registry, "REGISTRY_PATH", tmp_path / "registry.json")
    return sdir


def test_research_iteration_end_to_end(sandbox):
    src = load_strategy_path_source()
    cheating = src.replace("close = bars[\"close\"]", "close = bars[\"close\"].shift(-1)")
    sneaky = src.replace('close = bars["close"]',
                         'close = bars["close"]\n        close = close.where(close.rolling(1).mean() > 0)\n'
                         '        hi_all = bars["high"].max()\n        close = close.where(close < hi_all)')
    good = src.replace('rng.gt(0)', 'rng.gt(0) & (F.vol_regime(bars) != "low_vol")')
    assert good != src and sneaky != src
    fake = FakeAgents([cheating, sneaky, good])
    bars = synthetic(days=300, seed=11)
    out = research.research_iteration("orb_nifty_v1", bars, Settings(gate=GateConfig(lookahead_cuts=60)),
                                      agents=fake, log=lambda *a: None)
    # attempt 1 blocked by static check, attempt 2 by the look-ahead test, attempt 3 accepted
    assert fake.reviews == 1
    assert out.version == "orb_nifty_v2"
    assert out.status in ("approved", "rejected")
    entry = registry.get("orb_nifty_v2")
    assert entry["parent"] == "orb_nifty_v1" and entry["validation"] is not None
    assert (sandbox / "orb_nifty_v2.py").exists()
    assert "orb_nifty_v2" in registry.tree()


def test_groq_backend_retries_rate_limit_and_bad_json(monkeypatch):
    import json as _json
    import httpx

    monkeypatch.setattr(A.time, "sleep", lambda s: None)
    calls = []
    good = A.Hypothesis(title="t", issue="i", change="c", rationale="r", expected_effect="e", overfit_risk="o")

    def handler(request):
        calls.append(_json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "1"})
        content = '{"title": "missing fields"}' if len(calls) == 2 else good.model_dump_json()
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    g = A.GroqAgents(api_key="test", model="some-model")
    g.http = httpx.Client(base_url=A.GROQ_URL, transport=httpx.MockTransport(handler))
    w = A.Weakness(segment="s", symptom="x", likely_cause="y", evidence=[])
    out = g.hypothesize(A.Diagnosis(summary="s", primary=w, secondary=[]), "src", [])
    assert out == good
    assert len(calls) == 3                       # 429, then invalid JSON, then valid
    assert calls[2]["messages"][-1]["role"] == "user" and "did not match" in calls[2]["messages"][-1]["content"]
    assert calls[0]["response_format"] == {"type": "json_object"}


def test_provider_selection(monkeypatch):
    for k in ("LLM_PROVIDER", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    assert A.provider() == ""
    with pytest.raises(A.AgentError):
        A.make_agents()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert A.provider() == "anthropic"
    monkeypatch.setenv("GROQ_API_KEY", "y")
    assert A.provider() == "groq"
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    assert A.provider() == "anthropic"


def test_repair_source_fixes_double_escaped_code():
    good = (config.STRATEGY_DIR / "orb_nifty_v1.py").read_text()
    head, rest = good.split("from __future__", 1)
    broken = head + ("from __future__" + rest).replace("\n", "\\n")
    assert static_check(broken)                      # does not parse as given
    assert static_check(A.repair_source(broken)) == []
    assert A.repair_source("```python\n" + good + "```") == good.strip()
    assert A.repair_source(good) == good.strip()


def test_last_month_check_reported_but_does_not_decide_approval():
    from engine.validate import check_last_month
    bars = synthetic(days=400, seed=3)
    s = load_strategy("orb_nifty_v1")
    c = check_last_month(s, bars, CostModel(), GateConfig())
    assert c.name == "last_month" and c.data["days"] == 30
    assert c.data["end"] == str(bars.index[-1].date())
    assert c.data["metrics"]["trades"] <= 23  # one trade a day at most
    res = validate("orb_nifty_v1", s, bars)
    assert res.last_month is not None and "last_month" in res.summary()
    assert res.approved == all(x.passed for x in res.checks)  # gate unchanged by last-month result
    assert "LAST 1 MONTH:" in res.format()
