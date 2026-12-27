"""Learned best response (SNG ABR) evaluation: exploiter in slot 0 with five frozen target copies, against the
control of the target itself in slot 0 on the same seed, deals and rotations. The paired difference is the
exploiter's edge over the target's own result at a table of itself (0 in expectation for the control by
symmetry). A lower bound on how exploitable the target is in tournament play (thread "Rebuild the poker bot
around T1-icm", Experiment 3 stage 1).

    PYTHONPATH=. python research/sng_abr_eval.py --target sngnet:training/checkpoints/sng_t1_icm.npz \
        --exploiter sngnet:/home/user/e3/abr_t1/last.npz --seed 442 --blocks 100
"""
from __future__ import annotations

import argparse
import json
import sys

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from research.exploiter_sng import measures  # noqa: E402
from sng.runner import run_sng  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", required=True)
    ap.add_argument("--exploiter", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=100)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out")
    a = ap.parse_args()
    ctrl = run_sng([a.target] * 6, a.seed, a.blocks, workers=a.workers)
    expl = run_sng([a.exploiter] + [a.target] * 5, a.seed, a.blocks, workers=a.workers)
    b = ctrl["config"]["buy_in"]
    c, x = measures(ctrl, 0, b), measures(expl, 0, b)
    out = {"target": a.target, "exploiter": a.exploiter, "seed": a.seed, "blocks": a.blocks}
    for k in ("payout", "chips"):
        m, lo, hi = mean_ci([p - q for p, q in zip(x[k], c[k])])
        out[k] = [round(m, 4), round(lo, 4), round(hi, 4)]
    print(json.dumps(out))
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
