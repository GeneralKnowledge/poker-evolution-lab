"""The Level 1 reference, by version. Comparators are always named by their exact spec; a version is never
redefined. A new version needs its own frozen confirmation and the user's decision (experiments/REFERENCE_CHANGELOG.md).

    from poker.reference import CURRENT          # spec of the current Level 1 reference
"""
from __future__ import annotations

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
