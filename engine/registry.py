"""Model registry: every strategy version, its parent, hypothesis, verdict and status.

Status flow:  candidate -> rejected
                        -> approved -> paper -> live_ready
Only `approved` versions can start paper trading, and only paper versions that
meet the PaperConfig bar can be marked live_ready (by a human command).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .config import REGISTRY_PATH, STRATEGY_DIR, ensure_dirs

STATUSES = ["candidate", "rejected", "approved", "paper", "live_ready", "retired"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load() -> Dict[str, Any]:
    ensure_dirs()
    reg = json.loads(REGISTRY_PATH.read_text()) if REGISTRY_PATH.exists() else {"versions": {}}
    for f in sorted(STRATEGY_DIR.glob("*.py")):
        if f.stem.startswith("_"):
            continue
        reg["versions"].setdefault(f.stem, {"parent": None, "status": "candidate", "created": _now(),
                                            "hypothesis": None, "validation": None, "notes": []})
    return reg


def save(reg: Dict[str, Any]) -> None:
    ensure_dirs()
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2, default=str))


def get(version: str) -> Dict[str, Any]:
    reg = load()
    if version not in reg["versions"]:
        raise KeyError(f"unknown version {version}")
    return reg["versions"][version]


def update(version: str, **fields) -> Dict[str, Any]:
    reg = load()
    entry = reg["versions"].setdefault(version, {"parent": None, "status": "candidate", "created": _now(),
                                                 "hypothesis": None, "validation": None, "notes": []})
    if "status" in fields and fields["status"] not in STATUSES:
        raise ValueError(fields["status"])
    entry.update(fields)
    entry["updated"] = _now()
    save(reg)
    return entry


def family(version: str) -> str:
    m = re.match(r"^(.*)_v\d+$", version)
    return m.group(1) if m else version


def next_version(parent: str) -> str:
    fam = family(parent)
    nums = [int(m.group(1)) for v in load()["versions"]
            for m in [re.match(rf"^{re.escape(fam)}_v(\d+)$", v)] if m]
    return f"{fam}_v{max(nums, default=0) + 1}"


def lineage(version: str) -> List[str]:
    reg, out, cur = load(), [], version
    while cur:
        out.append(cur)
        cur = reg["versions"].get(cur, {}).get("parent")
    return out[::-1]


def best_active(family_name: Optional[str] = None) -> Optional[str]:
    """Newest version that passed validation (approved/paper/live_ready)."""
    reg = load()
    ok = [v for v, e in reg["versions"].items()
          if e["status"] in ("approved", "paper", "live_ready")
          and (family_name is None or family(v) == family_name)]
    def vnum(v: str) -> int:
        m = re.search(r"_v(\d+)$", v)
        return int(m.group(1)) if m else 0
    return max(ok, key=vnum) if ok else None


def tree() -> str:
    reg = load()["versions"]
    children: Dict[Optional[str], List[str]] = {}
    for v, e in reg.items():
        children.setdefault(e.get("parent"), []).append(v)
    lines: List[str] = []

    def walk(v: str, depth: int) -> None:
        e = reg[v]
        mark = {"rejected": "x", "approved": "+", "paper": "P", "live_ready": "L",
                "candidate": "?", "retired": "-"}[e["status"]]
        h = (e.get("hypothesis") or {}).get("title", "") if isinstance(e.get("hypothesis"), dict) else ""
        failed = (e.get("validation") or {}).get("failed") or []
        extra = f"  failed: {', '.join(failed)}" if failed else ""
        lines.append(f"{'   ' * depth}[{mark}] {v} ({e['status']}){'  - ' + h if h else ''}{extra}")
        for c in sorted(children.get(v, [])):
            walk(c, depth + 1)

    for root in sorted(children.get(None, [])):
        walk(root, 0)
    return "\n".join(lines)
