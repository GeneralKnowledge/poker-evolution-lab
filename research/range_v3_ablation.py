"""Range v3 ablation (dev seeds only): the same temper mixture with FIXED prior weights (no self-check) vs v3.
Separates "hedging over tempers" from "per-player trust that tracks reliability". Training population only.

    PYTHONPATH=. python research/range_v3_ablation.py --seed 85 --out results/range_v3_ablation_85.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.reads import selfcheck as SC  # noqa: E402
from research import range_v3_eval as E  # noqa: E402
from research.range_v2_eval import by, ci_diff, summary  # noqa: E402
from sng.runner import check_seed  # noqa: E402


class Fixed(SC.SelfCheck):
    """Weights stay at the prior: the per-player self-check is switched off, everything else identical."""

    def weights(self, name):
        z = sum(math.exp(x) for x in self.logprior)
        return [math.exp(x) / z for x in self.logprior]


def one(job):
    orig = E.SelfCheck

    def factory(tables, prior, forget):
        return Fixed(tables, prior=prior, forget=forget) if forget < 0 else orig(tables, prior=prior, forget=forget)
    E.SelfCheck = factory
    try:
        return E.one(job)
    finally:
        E.SelfCheck = orig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    configs = {"V": (0.995, E.SHARP), "Vfixed": (-1.0, E.SHARP)}
    jobs = [("train", f, a.seed, t, configs) for f in E.FIELDSETS["train"] for t in range(a.blocks)]
    rows = []
    with Pool(4, initializer=E._init, initargs=("results/range_v2_tables.json",)) as p:
        for r in p.imap_unordered(one, jobs):
            rows += r
    names = ["U", "C", "K", "V", "Vfixed"]
    for x in rows:
        x["seen_band"] = next(f"{lo}-{hi}" for lo, hi in ((0, 10), (10, 30), (30, 60), (60, 10**9)) if lo <= x["seen"] < hi)
    for x in rows:
        x["V_minus_fixed"] = x["V"] - x["Vfixed"]
    res = {"seed": a.seed, "all": summary(rows, names), "V_minus_Vfixed": ci_diff(rows, "V", "Vfixed"),
           "by_opponent": by(rows, "opp", names), "by_hands_seen": by(rows, "seen_band", names)}
    print(json.dumps({"loss": res["all"]["loss"], "V_minus_Vfixed": res["V_minus_Vfixed"],
                      "coverage": {k: res["all"]["coverage"][k] for k in ("V", "Vfixed")}}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
