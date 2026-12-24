"""RP4: place frozen roster agents (L1.1, L1.0, ICM0, T1-icm, T1-payout) on the push/fold frontier.

Each agent is asked, in real heads-up tournament spots (sng/scenarios.decision_obs, PokerKit state, full SNG
context, two players left of six), what it does with each of the 169 hand classes at equal stacks S:
- as the big blind facing the button's all-in: call or fold (exact in push/fold terms);
- as the button first in: all-in = push, a smaller raise is recorded separately, limp or fold = fold.
The button projection is an abstraction whenever the agent makes smaller raises; the share is reported.
Agents are fresh (no opponent history), so their reads are at their priors. Several agent seeds per class
average any randomness. Diagnostic only.

    python research/rp4_agents.py --out results/rp4/agents_dev.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, ".")
from poker.cfr.pushfold import CLASSES  # noqa: E402
from sng.scenarios import class_hands, decision_obs  # noqa: E402
from tournaments.opponents import make  # noqa: E402

AGENTS = {"L1.1": "e1b_hu_sc", "L1.0": "e1b_hu", "ICM0": "icm0",
          "T1-icm": "sngnet:training/checkpoints/sng_t1_icm.npz",
          "T1-payout": "sngnet:training/checkpoints/sng_t1_payout.npz"}
DEPTHS = [5.0, 8.0, 10.0, 12.0, 15.0, 20.0]


def project(spec: str, S: float, seeds: int):
    push, small, call = np.zeros(169), np.zeros(169), np.zeros(169)
    idx = {c: k for k, c in enumerate(CLASSES)}
    for cls, hand, _ in class_hands():
        k = idx[cls]
        for sd in range(seeds):
            ag = make(spec, 1000 + sd)
            ag.new_hand(1, 2)
            o = decision_obs([S, S], 1, hand, seed=sd)
            a = ag.act(o)
            if a.kind == "r":
                if a.amount >= o.max_raise_to:
                    push[k] += 1
                else:
                    small[k] += 1
            ag = make(spec, 2000 + sd)
            ag.new_hand(0, 2)
            o = decision_obs([S, S], 0, hand, actions={1: "a"}, seed=sd)
            call[k] += ag.act(o).kind in ("c", "r")
    return push / seeds, small / seeds, call / seeds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="results/rp4/agents_dev.json")
    a = ap.parse_args()
    out = json.load(open(a.out)) if os.path.exists(a.out) else {}
    t0 = time.time()
    for name, spec in AGENTS.items():
        if a.only and name not in a.only.split(","):
            continue
        out[name] = {"spec": spec, "seeds": a.seeds, "depths": {}}
        for S in DEPTHS:
            p, s, c = project(spec, S, a.seeds)
            out[name]["depths"][str(S)] = {"push": p.tolist(), "small_raise": s.tolist(), "call": c.tolist()}
            print(f"{name} S={S} {time.time() - t0:.0f}s", flush=True)
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        json.dump(out, open(a.out, "w"))
    print("wrote", a.out)


if __name__ == "__main__":
    main()
