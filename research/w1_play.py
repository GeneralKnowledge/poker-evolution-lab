"""W1 (weakness programme): play the whole-tournament attribution runs.

Slot 0 = the arm under study (L1.1 or T1-icm), the other five seats one of the nine frozen Level 1 fields, plus a
tenth field of five T1-icm copies (the strongest agent in instrument B). Same seed, deals and rotations for both
arms, so the arms are paired per tournament block. Histories keep every card, so attribution is done offline
(research/w1_attr.py). Diagnostic only: nothing is promoted and L1.1 is not changed.

    PYTHONPATH=. python research/w1_play.py --seed 381 --blocks 50 --hist /home/user/w1/d381
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, ".")
from research.level1_fields import FIELDS  # noqa: E402
from sng.runner import run_sng  # noqa: E402

T1 = "sngnet:training/checkpoints/sng_t1_icm.npz"
ARMS = {"L1.1": "e1b_hu_sc", "guard_post_facing": "w4guard:{field}", "T1-icm": T1,
        # W3 policy-swap oracles (poker/agents/w3_swap.py): L1.1 with T1-icm at one node
        **{f"swap_{k}": f"w3swap:{k}" for k in ("post_facing", "post_free", "post_all", "pre_all")},
        # T1 attribution (poker/agents/t1_swap.py): T1-icm with L1.1 at one node
        **{f"t1swap_{k}": f"t1swap:{k}" for k in ("pre_all", "hu", "weakshove", "pre_firstin", "pre_limp", "pre_raise",
                                                         "pre_allin", "pre_short", "pre_deep")},
        # W3 information oracle (poker/agents/w3_oracle.py): L1.1 rules, equity vs true cards at one node
        **{f"info_{k}": f"w3info:{k}" for k in ("post_facing", "post_free", "post_all")},
        # W4 fair information oracle (poker/agents/w4_fair.py): posterior from exact opponent programs, no cards
        "fair_post_facing": "w4fair:post_facing",
        # W4 ladder rung 1 (population-known oracle); {field} is filled with the field being played
        "pop_post_facing": "w4pop:{field}", "bank_post_facing": "w4bank",
        "fair2_post_facing": "w4fair2", "pop2_post_facing": "w4pop2:{field}"}
W1_FIELDS = {**FIELDS, "t1": [T1] * 5}


def path(d, seed, field, arm):
    return os.path.join(d, f"{seed}_{field}_{arm}.jsonl.gz")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=50)
    ap.add_argument("--hist", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--fields", default=",".join(W1_FIELDS))
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--confirm", action="store_true", help="preregistered run on a confirmation seed (9900-9999)")
    ap.add_argument("--plan", help="experiment cost-gate plan (research/expgate.py); required above stage-2 size")
    a = ap.parse_args()
    big = a.confirm or a.blocks > 10
    if big and not a.plan:
        sys.exit("refused: runs over 10 blocks or on confirmation seeds need --plan (research/expgate.py check)")
    if a.plan:
        from research.expgate import check
        errs = check(json.load(open(a.plan)))
        if errs:
            sys.exit("refused by the cost gate:\n" + "\n".join(errs))
    os.makedirs(a.hist, exist_ok=True)
    for field in a.fields.split(","):
        for arm in a.arms.split(","):
            p = path(a.hist, a.seed, field, arm)
            if os.path.exists(p):
                continue
            from research.w4_fields import ALL_FIELDS
            run_sng([ARMS[arm].format(field=field)] + ALL_FIELDS[field], a.seed, a.blocks, cfg="standard", workers=a.workers,
                    histories=p + ".part", allow_confirm=a.confirm)
            os.replace(p + ".part", p)
            print(field, arm, "done", flush=True)


if __name__ == "__main__":
    main()
