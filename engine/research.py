"""The self-improvement loop: evaluate -> diagnose -> hypothesize -> code -> review -> validate.

Each iteration produces at most one new version, saved as strategies/<family>_vN.py
with a research ticket in data/research/<version>.json. Rejected versions are kept
so the hypothesis agent knows not to repeat them.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from . import registry
from .agents import AgentError, ResearchAgents, make_agents
from .backtest import run_backtest
from .config import RESEARCH_DIR, Settings, ensure_dirs
from .data import split_by_days
from .evaluate import format_report, report
from .safety import lookahead_check, static_check
from .strategy_base import load_strategy, strategy_path
from .validate import validate


@dataclass
class IterationResult:
    version: Optional[str]
    status: str
    message: str


def _tried(parent: str) -> List[Dict[str, Any]]:
    """Hypotheses already tested on this lineage, with which gate checks failed."""
    out = []
    for v, e in registry.load()["versions"].items():
        if registry.family(v) != registry.family(parent) or not isinstance(e.get("hypothesis"), dict):
            continue
        val = e.get("validation") or {}
        out.append({"version": v, "title": e["hypothesis"].get("title"),
                    "change": e["hypothesis"].get("change"), "status": e["status"],
                    "failed_checks": val.get("failed", [])})
    return out


def research_iteration(parent: str, bars: pd.DataFrame, settings: Settings,
                       agents: Optional[ResearchAgents] = None, max_code_attempts: int = 3,
                       log=print) -> IterationResult:
    ensure_dirs()
    agents = agents or make_agents()
    gate = settings.gate
    is_end, _ = split_by_days(bars, gate.in_sample_frac)
    in_sample = bars[bars["date"].values <= is_end]

    parent_strat = load_strategy(parent)
    parent_src = strategy_path(parent).read_text()
    res = run_backtest(in_sample, parent_strat, costs=settings.costs, symbol=settings.symbol)
    rep = report(res.trades, res.n_days)
    log(format_report(rep, f"{parent} in-sample (all the agents see)"))

    ticket: Dict[str, Any] = {"parent": parent, "in_sample_end": str(is_end), "report": rep}
    version = registry.next_version(parent)
    try:
        log("\n[diagnose] reading the evidence ...")
        diag = agents.diagnose(rep, parent_src)
        log(f"  primary weakness: {diag.primary.segment}: {diag.primary.symptom}")
        log(f"  likely cause: {diag.primary.likely_cause}")

        log("[hypothesize] one testable change ...")
        hyp = agents.hypothesize(diag, parent_src, _tried(parent))
        log(f"  {hyp.title}: {hyp.change}")
        ticket.update(diagnosis=diag.model_dump(), hypothesis=hyp.model_dump())

        feedback, source, review = None, None, None
        for attempt in range(1, max_code_attempts + 1):
            log(f"[code] attempt {attempt} ...")
            change = agents.code(hyp, parent_src, feedback)
            source = change.source
            problems = static_check(source)
            if not problems:
                path = strategy_path(version)
                path.write_text(source)
                try:
                    cand = load_strategy(version)
                    ok, why = lookahead_check(cand, in_sample, cuts=gate.lookahead_cuts, seed=gate.seed)
                    if not ok:
                        problems.append(f"look-ahead test failed: {why}")
                    smoke = run_backtest(in_sample, cand, costs=settings.costs)
                    if len(smoke.trades) == 0:
                        problems.append("strategy produced zero trades in-sample")
                except Exception as e:  # noqa: BLE001 - any crash goes back to the coder
                    problems.append(f"runtime error: {type(e).__name__}: {e}")
                if problems:
                    path.unlink(missing_ok=True)
            if problems:
                feedback = "\n".join(f"- {p}" for p in problems)
                log(f"  mechanical checks failed:\n{feedback}")
                continue
            log("[review] independent review ...")
            review = agents.review(hyp, parent_src, source)
            if review.approved and not review.lookahead_risk:
                break
            feedback = "\n".join(f"- {i}" for i in review.issues) or "- reviewer rejected without detail"
            log(f"  reviewer rejected:\n{feedback}")
            strategy_path(version).unlink(missing_ok=True)
            review = None
        ticket["agent_log"] = agents.log

        if review is None:
            ticket["outcome"] = "no acceptable implementation"
            _write_ticket(version, ticket)
            return IterationResult(None, "abandoned", f"could not produce a clean implementation of '{hyp.title}'")

        registry.update(version, parent=parent, status="candidate", hypothesis=hyp.model_dump(),
                        review=review.model_dump())
        log(f"\n[validate] {version} faces the gate (out-of-sample data the agents never saw) ...")
        result = validate(version, load_strategy(version), bars, settings.costs, gate, parent_strat)
        log(result.format())
        status = "approved" if result.approved else "rejected"
        registry.update(version, status=status,
                        validation={**result.summary(), "failed": result.failed()})
        ticket["validation"] = result.summary()
        ticket["outcome"] = status
        _write_ticket(version, ticket)
        return IterationResult(version, status, hyp.title)
    except AgentError as e:
        ticket["error"] = str(e)
        ticket["agent_log"] = agents.log
        _write_ticket(version + "_failed", ticket)
        strategy_path(version).unlink(missing_ok=True)
        return IterationResult(None, "error", str(e))


def _write_ticket(name: str, ticket: Dict[str, Any]) -> None:
    (RESEARCH_DIR / f"{name}.json").write_text(json.dumps(ticket, indent=2, default=str))


def run_loop(start: str, bars: pd.DataFrame, settings: Settings, iterations: int = 1,
             agents: Optional[ResearchAgents] = None, log=print) -> List[IterationResult]:
    """Run several iterations. Each one builds on the newest approved version."""
    results, parent = [], start
    agents = agents or make_agents()
    log(f"LLM: {type(agents).__name__} ({agents.model})")
    for i in range(iterations):
        log(f"\n================ research iteration {i + 1}/{iterations} (parent {parent}) ================")
        r = research_iteration(parent, bars, settings, agents, log=log)
        results.append(r)
        if r.status == "approved" and r.version:
            parent = r.version
        if r.status == "error":
            break
    return results
