"""AI research agents (Claude). Four roles, each a separate call with its own brief:

  diagnose    reads the in-sample evaluation report, names the single biggest weakness
  hypothesize turns it into ONE testable change, avoiding ideas already rejected
  code        edits the parent strategy file to implement exactly that change
  review      an independent check of the diff: look-ahead, logic, one-change rule

The agents only ever see in-sample results. They never see out-of-sample numbers,
and they never decide approval: that is engine/validate.py.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional, Type, TypeVar

from pydantic import BaseModel

from .config import MODEL


class Weakness(BaseModel):
    segment: str
    symptom: str
    likely_cause: str
    evidence: List[str]


class Diagnosis(BaseModel):
    summary: str
    primary: Weakness
    secondary: List[Weakness]


class Hypothesis(BaseModel):
    title: str
    issue: str
    change: str
    rationale: str
    expected_effect: str
    overfit_risk: str


class CodeChange(BaseModel):
    source: str
    summary: str


class Review(BaseModel):
    approved: bool
    lookahead_risk: bool
    implements_hypothesis: bool
    one_change_only: bool
    issues: List[str]


T = TypeVar("T", bound=BaseModel)

STRATEGY_API = """\
Strategy file contract (strategies/<version>.py):
- Imports allowed: numpy, pandas, math, typing, `from engine import features as F`,
  `from engine.strategy_base import StrategyBase`. Nothing else: no I/O, no network, no os/sys.
- Define `class Strategy(StrategyBase)` with: description (str), default_params (dict),
  param_grid (dict of param -> list of 2-4 values that includes the default), and
  `generate(self, bars, p) -> pd.DataFrame` aligned to bars.index with columns:
    signal (1 long, -1 short, 0 none; decided at the CLOSE of the bar),
    stop (protective stop price when signal != 0), rr (target as multiple of risk; 0 = exit at close),
    reason (short string; also use it to label deliberately skipped setups, e.g. "skip_low_atr").
- `bars` columns: open, high, low, close, volume, date (session date). Index: IST timestamps,
  hourly bars from 09:15; the last bar of a session is 15:15.
- The engine enters at the next bar's open and is flat by the session close.
- Causal helpers in engine.features (F): atr(bars,n), ema(series,n), rolling_median(series,n),
  bar_of_day(bars), opening_range(bars,n_bars) -> (hi, lo), prev_day_close(bars),
  daily_atr(bars,n) (yesterday's), gap_pct(bars), vol_regime(bars) -> 'high_vol'/'low_vol'/'unknown',
  true_range(bars).
- NO LOOK-AHEAD: the value at bar t may use only bars <= t. Never shift(-k), never use
  whole-series statistics (mean/max over all rows), never use groupby(...).transform over a
  full session (it includes later bars of the same day), never peek at the session close.
  The engine re-runs the strategy on truncated history to catch this.
"""


GROQ_URL = "https://api.groq.com/openai/v1"
# tried in order when GROQ_MODEL is not set; the first one your key can use wins
GROQ_PREFERRED = ["openai/gpt-oss-120b", "moonshotai/kimi-k2-instruct-0905", "moonshotai/kimi-k2-instruct",
                  "qwen/qwen3-32b", "llama-3.3-70b-versatile"]


def provider() -> str:
    """LLM_PROVIDER env var, else whichever key is present (Groq preferred if both)."""
    p = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if p:
        return p
    if os.environ.get("GROQ_API_KEY"):
        return "groq"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "anthropic"
    return ""


def make_agents() -> "ResearchAgents":
    p = provider()
    if p == "groq":
        return GroqAgents()
    if p == "anthropic":
        return ResearchAgents()
    raise AgentError("No LLM key found. Put GROQ_API_KEY=... (free) or ANTHROPIC_API_KEY=... in .env")


class ResearchAgents:
    def __init__(self, client: Any = None, model: str = MODEL):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client
        self.model = model
        self.log: List[Dict[str, Any]] = []

    def _ask(self, role: str, system: str, user: str, schema: Type[T], effort: str) -> T:
        import anthropic

        try:
            resp = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": effort},
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
            )
        except anthropic.RateLimitError as e:
            raise AgentError(f"{role}: rate limited, try again later ({e.message})") from e
        except anthropic.AuthenticationError as e:
            raise AgentError(f"{role}: no valid credentials. Set ANTHROPIC_API_KEY.") from e
        except anthropic.APIStatusError as e:
            raise AgentError(f"{role}: API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise AgentError(f"{role}: network error: {e}") from e
        if resp.stop_reason == "refusal":
            raise AgentError(f"{role}: model declined the request")
        if resp.stop_reason == "max_tokens" or resp.parsed_output is None:
            raise AgentError(f"{role}: response incomplete (stop_reason={resp.stop_reason})")
        out = resp.parsed_output
        self.log.append({"role": role, "request_id": getattr(resp, "_request_id", None),
                         "input": user, "output": out.model_dump(),
                         "usage": {"input": resp.usage.input_tokens, "output": resp.usage.output_tokens}})
        return out

    def diagnose(self, report: Dict[str, Any], parent_source: str) -> Diagnosis:
        system = ("You are the diagnosis agent in a trading research team. You read backtest evidence "
                  "and identify where a strategy loses money and why. Cite numbers from the report. "
                  "Prefer weaknesses with enough trades to be real over small noisy segments.")
        report = dict(report)  # keep prompts small for rate-limited free tiers
        report["segments"] = sorted(report.get("segments", []), key=lambda s: s["total_r"])[:20]
        user = (f"Strategy source:\n```python\n{parent_source}\n```\n\n"
                f"In-sample evaluation report (R units; segments by session time, volatility regime, "
                f"direction, weekday, exit reason and gap tags; MAE/MFE stats):\n"
                f"```json\n{json.dumps(report, indent=1, default=str)}\n```\n\n"
                "Identify the primary weakness and up to two secondary ones.")
        return self._ask("diagnose", system, user, Diagnosis, effort="medium")

    def hypothesize(self, diagnosis: Diagnosis, parent_source: str, tried: List[Dict[str, Any]]) -> Hypothesis:
        system = ("You are the hypothesis agent. Turn one diagnosed weakness into exactly ONE testable "
                  "change to the strategy: a filter, an exit rule, or a parameter, never several at once. "
                  "Prefer simple, economically sensible changes that generalise (volatility, spread, "
                  "time-of-day, trend context) over curve-fit thresholds. Use only information available "
                  "at the signal bar's close.")
        past = json.dumps(tried, indent=1, default=str) if tried else "none yet"
        user = (f"Diagnosis:\n{diagnosis.model_dump_json(indent=1)}\n\n"
                f"Current strategy:\n```python\n{parent_source}\n```\n\n"
                f"Ideas already tried on this lineage and the gate checks they failed "
                f"(do not repeat them):\n{past}\n\nPropose one change.")
        return self._ask("hypothesize", system, user, Hypothesis, effort="high")

    def code(self, hypothesis: Hypothesis, parent_source: str, feedback: Optional[str] = None) -> CodeChange:
        system = ("You are the coding agent. You edit a strategy file to implement exactly one hypothesis "
                  "and change nothing else. Keep the existing style. Add any new parameter to "
                  "default_params and param_grid. Return the complete new file.\n\n" + STRATEGY_API)
        user = (f"Hypothesis:\n{hypothesis.model_dump_json(indent=1)}\n\n"
                f"Parent strategy file:\n```python\n{parent_source}\n```\n")
        if feedback:
            user += f"\nYour previous attempt was rejected. Fix these problems:\n{feedback}\n"
        user += "\nReturn the full updated file in `source` and a one-line `summary`."
        out = self._ask("code", system, user, CodeChange, effort="high")
        out.source = repair_source(out.source)
        return out

    def review(self, hypothesis: Hypothesis, parent_source: str, new_source: str) -> Review:
        system = ("You are an independent code reviewer for trading strategies. You did not write this "
                  "change. Approve it only if it implements the stated hypothesis, makes one logical "
                  "change, has no look-ahead bias (every value at bar t uses only bars <= t), and has no "
                  "logic errors (wrong sign for shorts, NaN handling that silently drops or adds trades, "
                  "stops on the wrong side). Be strict; list concrete issues.\n\n" + STRATEGY_API)
        user = (f"Hypothesis:\n{hypothesis.model_dump_json(indent=1)}\n\n"
                f"Parent:\n```python\n{parent_source}\n```\n\nCandidate:\n```python\n{new_source}\n```")
        return self._ask("review", system, user, Review, effort="high")


class AgentError(RuntimeError):
    pass


def repair_source(src: str) -> str:
    """Undo double-escaping some models produce in JSON (literal \\n, \\t, \\" inside code).

    Only applied when the code as given does not parse and the repaired version does.
    """
    import ast

    src = src.strip()
    if src.startswith("```"):
        src = src.split("\n", 1)[1] if "\n" in src else ""
        src = src.rsplit("```", 1)[0].strip()
    try:
        ast.parse(src)
        return src
    except SyntaxError:
        pass
    fixed = src.rstrip("\\").rstrip() + "\n"
    for _ in range(3):  # some replies are escaped more than once
        fixed = fixed.replace("\\\n", "\n")  # stray backslash before each real line break
        try:
            ast.parse(fixed)
            return fixed
        except SyntaxError:
            pass
        fixed = fixed.replace("\\\\", "\\").replace("\\r\\n", "\n").replace("\\n", "\n") \
            .replace("\\t", "    ").replace('\\"', '"')
        try:
            ast.parse(fixed)
            return fixed
        except SyntaxError:
            continue
    return src


class GroqAgents(ResearchAgents):
    """Same four roles on Groq's free tier (OpenAI-compatible chat API, JSON mode).

    Groq has no schema-enforced output for every model, so the reply is validated
    against the same pydantic schema and the model is asked again if it doesn't match.
    """

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        import httpx

        key = api_key or os.environ.get("GROQ_API_KEY")
        if not key:
            raise AgentError("GROQ_API_KEY is not set")
        self.http = httpx.Client(base_url=GROQ_URL, timeout=180,
                                 headers={"Authorization": f"Bearer {key}"})
        self.model = model or os.environ.get("GROQ_MODEL") or self._pick_model()
        self.client = None
        self.log = []

    def _pick_model(self) -> str:
        r = self.http.get("/models")
        if r.status_code == 401:
            raise AgentError("Groq rejected the API key (401). Check GROQ_API_KEY in .env")
        r.raise_for_status()
        available = {m["id"] for m in r.json().get("data", []) if m.get("active", True)}
        for m in GROQ_PREFERRED:
            if m in available:
                return m
        raise AgentError(f"none of {GROQ_PREFERRED} available; set GROQ_MODEL to one of {sorted(available)}")

    def _post(self, payload: Dict[str, Any], role: str) -> Dict[str, Any]:
        for attempt in range(6):
            r = self.http.post("/chat/completions", json=payload)
            if r.status_code == 429:  # free-tier rate limit: wait as told, then retry
                wait = float(r.headers.get("retry-after", 20))
                time.sleep(min(max(wait, 2.0), 90.0))
                continue
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 401:
                raise AgentError(f"{role}: Groq rejected the API key (401)")
            if r.status_code >= 400:
                raise AgentError(f"{role}: Groq error {r.status_code}: {r.text[:300]}")
            return r.json()
        raise AgentError(f"{role}: Groq kept rate-limiting or failing; try again later")

    def _ask(self, role: str, system: str, user: str, schema: Type[T], effort: str) -> T:
        schema_json = json.dumps(schema.model_json_schema())
        messages = [
            {"role": "system", "content": system + "\n\nReply with ONE JSON object only, no prose, matching "
                                                   f"this JSON schema exactly:\n{schema_json}"},
            {"role": "user", "content": user},
        ]
        last_err = ""
        for attempt in range(3):
            data = self._post({"model": self.model, "messages": messages, "temperature": 0.2,
                               "max_completion_tokens": 8000,
                               "response_format": {"type": "json_object"}}, role)
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            try:
                out = schema.model_validate_json(text)
            except Exception as e:  # noqa: BLE001 - invalid JSON or schema mismatch: ask again
                last_err = str(e)[:800]
                messages += [{"role": "assistant", "content": text[:4000]},
                             {"role": "user", "content": f"That JSON did not match the schema: {last_err}\n"
                                                         "Reply again with only the corrected JSON object."}]
                continue
            usage = data.get("usage", {})
            self.log.append({"role": role, "model": self.model, "input": user, "output": out.model_dump(),
                             "usage": {"input": usage.get("prompt_tokens"),
                                       "output": usage.get("completion_tokens")}})
            return out
        raise AgentError(f"{role}: {self.model} did not return valid JSON after 3 tries ({last_err[:200]})")
