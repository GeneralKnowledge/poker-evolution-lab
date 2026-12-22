"""The Level 1 reference, by version. Comparators are always named by their exact spec; a version is never
redefined. A new version needs its own frozen confirmation and the user's decision (experiments/REFERENCE_CHANGELOG.md).

    from poker.reference import CURRENT          # spec of the current Level 1 reference
"""
from __future__ import annotations

import hashlib
import os
import subprocess

REFERENCES = [
    {"version": "L1.0", "spec": "e1b_hu", "since": "2026-12-21",
     "what": "E1-B + heads-up seat fix", "evidence": "experiments/level1 contract (PR 24)",
     "status": "historical baseline, immutable"},
    {"version": "L1.1", "spec": "e1b_hu_sc", "since": "2026-12-22",
     "what": "L1.0 plus one narrow correction: facing a single pre-flop all-in raise with nobody else in "
             "voluntarily, the shover's range is the push/fold width for its depth and position and the call is "
             "decided on ICM equity",
     "evidence": "experiments/c3_shove_response_result.md (frozen 49ba424; seeds 9908/9909)",
     "limitations": ["from the small blind, the big blind still to act is ignored",
                     "payout non-inferior, NOT superior: no general SNG strength claim",
                     "P1 and P3 still fail in absolute terms (inherited from L1.0)",
                     "monitoring item: weak_lag / HJ slice -3.8 [-11.1, +3.4] bb/100"],
     "status": "current"},
]
CURRENT = next(r["spec"] for r in REFERENCES if r["status"] == "current")
VERSION = {r["spec"]: r["version"] for r in REFERENCES}

# source files that define each version's play (a version's code hash covers all of them)
SOURCES = {"e1b_hu": ["poker/agents/e1b_hu.py", "poker/agents/mathematical.py"],
           "e1b_hu_sc": ["poker/agents/l1_shovecall.py", "poker/agents/e1b_hu.py", "poker/agents/mathematical.py",
                         "poker/agents/icm0.py", "poker/agents/regime_agent.py"]}
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def provenance(spec: str) -> dict:
    """Commit SHA of the checkout, whether it has uncommitted changes, and a SHA-256 of the spec's source files."""
    def git(*a):
        try:
            return subprocess.run(["git", *a], cwd=_ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
        except Exception:  # noqa: BLE001
            return None
    out = {"spec": spec, "version": VERSION.get(spec), "commit": git("rev-parse", "HEAD"),
           "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}
    out["code_sha256"] = code_sha256()
    files = SOURCES.get(spec)
    if files:
        d = hashlib.sha256()
        for f in files:
            d.update(f.encode() + b"\0" + open(os.path.join(_ROOT, f), "rb").read())
        out["source_sha256"] = d.hexdigest()
    return out


CODE_DIRS = ("poker", "sng", "tournaments")


def code_sha256() -> str:
    """SHA-256 over every .py file that can change how a game is played (poker/, sng/, tournaments/)."""
    d = hashlib.sha256()
    for top in CODE_DIRS:
        for dp, dns, fns in sorted(os.walk(os.path.join(_ROOT, top))):
            dns.sort()
            for f in sorted(fns):
                if f.endswith(".py"):
                    rel = os.path.relpath(os.path.join(dp, f), _ROOT)
                    d.update(rel.encode() + b"\0" + open(os.path.join(dp, f), "rb").read())
    return d.hexdigest()


class ProvenanceError(Exception):
    pass


def check_reuse(recorded: dict | None, spec: str) -> None:
    """Refuse to reuse a stored history whose provenance is missing or differs from the code now running."""
    if not recorded:
        raise ProvenanceError(f"{spec}: stored history has no provenance record; delete it or rerun")
    now = provenance(spec)
    for k in ("spec", "code_sha256", "source_sha256"):
        if recorded.get(k) != now.get(k):
            raise ProvenanceError(f"{spec}: stored history {k} {recorded.get(k)!r} != current {now.get(k)!r}")
