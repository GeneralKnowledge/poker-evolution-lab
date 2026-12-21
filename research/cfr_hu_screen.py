"""Heads-up short-stack CFR stages vs E1-B+HU (experiments/cfr_hu_prereg.md).

Setting 1: six-player Sit & Go, the nine Level 1 fields; only the heads-up phase differs between arms.
Setting 2: heads-up Sit & Go from fixed starting depths against single opponents.
Payout and chip EV per arm, paired against A and against the previous stage; plus, from the histories, how
the candidate's heads-up preflop decisions split between solver nodes and fallback reasons.
"""
from __future__ import annotations

import argparse
import dataclasses
import gzip
import json
import os
from collections import Counter

from research.e1c_sng import FIELDS, paired
from sng.config import PRESETS
from sng.runner import run_sng

ARMS = {"A": "e1b_hu", "B": "cfr_hu:pushfold", "C1": "cfr_hu:limp", "C2": "cfr_hu:minraise", "C3": "cfr_hu:reshove"}
PAIRS = [("B", "A"), ("C1", "A"), ("C2", "A"), ("C3", "A"), ("C1", "B"), ("C2", "C1"), ("C3", "C2")]
HU_OPP = ["e1b_hu", "mathematical", "weak:station", "weak:passive", "weak:lag", "weak:fitfold", "weak:beginner"]
DEPTHS = [6, 10, 15, 20]


def routing(path, stage):
    """Candidate (entrant 0) heads-up preflop decisions: solver node or fallback reason (from the histories)."""
    from poker.agents.cfr_hu import CFRHUAgent
    from sng.situations import history_decisions
    ag = CFRHUAgent(0, stage=stage)
    c = Counter()
    with gzip.open(path, "rt") as f:
        for line in f:
            for _h, _k, e, obs, _sit in history_decisions(json.loads(line)):
                if e != 0 or obs.n_players != 2 or obs.street != 0:
                    continue
                node, why = ag._node(obs)
                c[node or "fallback:" + why] += 1
    return dict(c)


def run_setting(lineups, cfg, seed, blocks, hist_dir, tag, confirm):
    out = {}
    for key, opp in lineups.items():
        runs = {}
        for arm, spec in ARMS.items():
            hp = os.path.join(hist_dir, f"{seed}_{tag}_{key}_{arm}.jsonl.gz")
            runs[arm] = run_sng([spec] + opp, seed, blocks, cfg, workers=4, histories=hp, allow_confirm=confirm)
            print(tag, key, arm, round(runs[arm]["agents"][0]["payout_return"], 3), f"{runs[arm]['seconds']:.0f}s",
                  flush=True)
        fo = {"payout_return": {k: v["agents"][0]["payout_return"] for k, v in runs.items()}, "paired": {},
              "routing": {}}
        for a, b in PAIRS:
            fo["paired"][f"{a} - {b}"] = paired(runs[a], runs[b], 0)
        for arm, spec in ARMS.items():
            if arm != "A":
                fo["routing"][arm] = routing(os.path.join(hist_dir, f"{seed}_{tag}_{key}_{arm}.jsonl.gz"),
                                             spec.split(":")[1])
        out[key] = fo
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=100)
    ap.add_argument("--hist-dir", default="/home/user/dis/cfr_hu")
    ap.add_argument("--out", required=True)
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--settings", default="1,2")
    a = ap.parse_args()
    os.makedirs(a.hist_dir, exist_ok=True)
    res = {"seed": a.seed, "blocks": a.blocks, "arms": ARMS}
    if "1" in a.settings:
        res["six_max"] = run_setting(FIELDS, "standard", a.seed, a.blocks, a.hist_dir, "six", a.confirm)
        json.dump(res, open(a.out, "w"), indent=1)
    if "2" in a.settings:
        res["heads_up"] = {}
        for d in DEPTHS:
            cfg = dataclasses.replace(PRESETS["hu"], name=f"hu{d}", stack=20 * d)
            res["heads_up"][str(d)] = run_setting({o: [o] for o in HU_OPP}, cfg, a.seed, a.blocks, a.hist_dir,
                                                  f"hu{d}", a.confirm)
            json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
