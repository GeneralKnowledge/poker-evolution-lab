"""Experiment cost gate (lab rule, user 2026-12-26): no run is launched before it declares how it will be cheap.

A plan is a small JSON file (template: experiments/gate/TEMPLATE.json). The gate checks it before launch, sizes runs
from pilot variance, and keeps a ledger of planned vs actual cost and what was learned.

    python research/expgate.py check  PLAN.json                # refuses an incomplete or unjustified plan
    python research/expgate.py pilot  --hist DIR --seed S --arm A --base B [--fix] --out PILOT.json
    python research/expgate.py size   PILOT.json --min-effect 0.05 [--half-width 0.03] [--power 0.8]
    python research/expgate.py log    PLAN.json --actual-min 42 --outcome "..." [--decided "..."]

Stages and wall-time targets (more needs `justification` in the plan):
  1 cheap diagnostic   <= 15 min   saved histories, exact replay, shadow beliefs on L1.1 states, fixtures
  2 controlled         <= 30 min   small paired samples, fixed seeds, ablations
  3 development        <= 90 min   more seeds/fields/states; needs a stage-2 pilot file for sizing
  4 confirmation       any         frozen + preregistered; needs a pilot file and a computed sample size
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

BUDGET = {1: 15, 2: 30, 3: 90, 4: None}
REQUIRED = ["name", "question", "stage", "cheap_diagnostic", "expected_runtime_min", "scaling_condition",
            "stop_rules", "metric", "min_effect_worth_detecting", "reuses"]
LEDGER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "experiments", "gate", "ledger.jsonl")
Z = {0.8: 0.8416, 0.9: 1.2816}


def check(plan: dict) -> list[str]:
    errs = [f"missing field: {k}" for k in REQUIRED if k not in plan or plan[k] in ("", None, [])]
    st = plan.get("stage")
    if st not in BUDGET:
        errs.append("stage must be 1, 2, 3 or 4")
        return errs
    cap = BUDGET[st]
    if cap is not None and plan.get("expected_runtime_min", 0) > cap and not plan.get("justification"):
        errs.append(f"stage {st} target is {cap} min; expected {plan['expected_runtime_min']} min needs a justification")
    if st >= 3:
        p = plan.get("pilot_file")
        if not p or not os.path.exists(p):
            errs.append("stage 3/4 needs `pilot_file` (from `expgate.py pilot`) to size the run")
        if not plan.get("sample_size"):
            errs.append("stage 3/4 needs `sample_size` (from `expgate.py size`)")
    if st == 4 and not plan.get("prereg"):
        errs.append("stage 4 needs `prereg` (frozen commit + file)")
    if not any(r.get("kind") == "validity" for r in plan.get("stop_rules", []) if isinstance(r, dict)):
        errs.append("stop_rules needs at least one {\"kind\": \"validity\", ...} rule (leak test, replay check, ...)")
    if any(r.get("kind") == "peek" for r in plan.get("stop_rules", []) if isinstance(r, dict)):
        errs.append("no stopping on ordinary confidence intervals (`peek`); use validity or a sequential boundary")
    return errs


def pilot(hist, seed, arm, base, fix=False):
    from research.w3_swap_report import per_block
    strong = ["soft", "competent", "deceptive"]
    weak = ["weak_station", "weak_passive", "weak_lag", "weak_fitfold", "weak_beginner", "weak_mixed"]
    fixed = {"weak_beginner", "weak_mixed", "deceptive"}

    def name(x, f):
        if fix and f in fixed and x in ("fair_post_facing", "pop_post_facing"):
            return x.replace("fair_", "fair2_").replace("pop_", "pop2_")
        return x
    A = {f: per_block(hist, seed, f, name(arm, f)) for f in strong + weak}
    B = {f: per_block(hist, seed, f, name(base, f)) for f in strong + weak}
    have = [f for f in strong + weak if A[f] and B[f]]
    ts = sorted(set.intersection(*[set(A[f]) & set(B[f]) for f in have]))
    s, w = [f for f in strong if f in have], [f for f in weak if f in have]
    out = []
    for t in ts:
        parts = []
        if s:
            parts.append(sum(A[f][t]["aivat"] - B[f][t]["aivat"] for f in s) / len(s))
        if w:
            parts.append(sum(A[f][t]["aivat"] - B[f][t]["aivat"] for f in w) / len(w))
        out.append(sum(parts) / len(parts))
    return {"hist": hist, "seed": seed, "arm": arm, "base": base, "fields": have, "per_block": out}


def size(series, min_effect, half_width=None, power=0.8, alpha_z=1.96):
    n = len(series)
    m = statistics.mean(series)
    sd = statistics.stdev(series)
    # conservative SD: one-sided 80% upper bound from the chi-square (Wilson-Hilferty) approximation
    k = n - 1
    q = k * (1 - 2 / (9 * k) - 0.8416 * math.sqrt(2 / (9 * k))) ** 3
    sd_up = sd * math.sqrt(k / q)
    out = {"pilot_blocks": n, "pilot_effect": round(m, 4), "sd_block": round(sd, 4), "sd_block_upper80": round(sd_up, 4),
           "blocks_for_power": math.ceil(((alpha_z + Z[power]) * sd_up / min_effect) ** 2)}
    if half_width:
        out["blocks_for_half_width"] = math.ceil((alpha_z * sd_up / half_width) ** 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("plan")
    p = sub.add_parser("pilot")
    for k in ("--hist", "--arm", "--base", "--out"):
        p.add_argument(k, required=True)
    p.add_argument("--seed", type=int, required=True); p.add_argument("--fix", action="store_true")
    s = sub.add_parser("size"); s.add_argument("pilot"); s.add_argument("--min-effect", type=float, required=True)
    s.add_argument("--half-width", type=float); s.add_argument("--power", type=float, default=0.8)
    lg = sub.add_parser("log"); lg.add_argument("plan"); lg.add_argument("--actual-min", type=float, required=True)
    lg.add_argument("--outcome", required=True); lg.add_argument("--decided", default="")
    a = ap.parse_args()
    if a.cmd == "check":
        errs = check(json.load(open(a.plan)))
        print("\n".join(errs) if errs else "ok")
        sys.exit(1 if errs else 0)
    if a.cmd == "pilot":
        r = pilot(a.hist, a.seed, a.arm, a.base, a.fix)
        json.dump(r, open(a.out, "w"))
        print(f"{len(r['per_block'])} blocks, {len(r['fields'])} fields -> {a.out}")
    if a.cmd == "size":
        print(json.dumps(size(json.load(open(a.pilot))["per_block"], a.min_effect, a.half_width, a.power)))
    if a.cmd == "log":
        plan = json.load(open(a.plan))
        os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
        row = {"when": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "name": plan["name"], "stage": plan["stage"],
               "expected_min": plan["expected_runtime_min"], "actual_min": a.actual_min, "outcome": a.outcome,
               "decided": a.decided, "info_per_hour": a.decided and round(60 / max(a.actual_min, 1), 2)}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(row) + "\n")
        print("logged")


if __name__ == "__main__":
    main()
