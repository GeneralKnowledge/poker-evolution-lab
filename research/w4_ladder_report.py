"""W4 ladder report: oracle arms vs L1.1 on one seed, the share of the fair oracle's (and the card oracle's) gain
each recovers, with bootstrap intervals over tournament blocks, pooled (Level 1 pooling) and by field group.

    PYTHONPATH=. python research/w4_ladder_report.py --hist /home/user/w1/c9970 --seed 9970 \
        --arms swap_post_facing,fair_post_facing,pop_post_facing,info_post_facing --out results/w4/ladder_9970.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys

sys.path.insert(0, ".")
from research.w1_attr import GROUPS  # noqa: E402
from research.w3_swap_report import FIELDS_W1, mci, per_block  # noqa: E402

SETS = {"multi_program": ["soft", "competent", "deceptive", "weak_mixed"],
        "single_program": ["weak_station", "weak_passive", "weak_lag", "weak_fitfold", "weak_beginner", "t1"],
        "bias": ["weak_station", "weak_passive", "weak_fitfold"], "uncertainty": ["competent", "t1"],
        "hard_to_read": ["soft", "competent", "weak_lag"]}


def pooled_series(d, ref, m="aivat"):
    ts = sorted(set.intersection(*[set(d[f]) for f in GROUPS["original"] + GROUPS["league"]]))
    out = {}
    for t in ts:
        def pv(src):
            return 0.5 * sum(src[f][t][m] for f in GROUPS["original"]) / 3 + \
                0.5 * sum(src[f][t][m] for f in GROUPS["league"]) / 6
        out[t] = pv(d) - pv(ref)
    return out


def set_series(d, ref, fields, m="aivat"):
    fs = [f for f in fields if d.get(f) and ref.get(f)]
    ts = sorted(set.intersection(*[set(d[f]) for f in fs]))
    return {t: sum(d[f][t][m] - ref[f][t][m] for f in fs) / len(fs) for t in ts}


def ratio_ci(num, den, n_boot=2000, seed=1):
    ts = sorted(set(num) & set(den))
    rng = random.Random(seed)
    point = sum(num[t] for t in ts) / max(1e-9, sum(den[t] for t in ts))
    bs = []
    for _ in range(n_boot):
        s = [rng.choice(ts) for _ in ts]
        d = sum(den[t] for t in s)
        if abs(d) > 1e-9:
            bs.append(sum(num[t] for t in s) / d)
    bs.sort()
    return [round(point, 3), round(bs[int(0.025 * len(bs))], 3), round(bs[int(0.975 * len(bs)) - 1], 3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--arms", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ref = {f: per_block(a.hist, a.seed, f, "L1.1") for f in FIELDS_W1}
    arms = {x: {f: per_block(a.hist, a.seed, f, x) for f in FIELDS_W1} for x in a.arms.split(",")}
    out = {"seed": a.seed, "vs_L1.1": {}, "share_of_fair": {}, "share_of_card": {}, "pairs": {}}
    series = {}
    for x, d in arms.items():
        if not all(d[f] for f in FIELDS_W1):
            continue
        s = {"pooled": pooled_series(d, ref)}
        s.update({k: set_series(d, ref, v) for k, v in SETS.items()})
        s.update({f: set_series(d, ref, [f]) for f in FIELDS_W1})
        series[x] = s
        out["vs_L1.1"][x] = {k: mci(list(v.values())) for k, v in s.items()}
        out["vs_L1.1"][x]["pooled_raw"] = mci(list(pooled_series(d, ref, "raw").values()))
        out["vs_L1.1"][x]["pooled_chips"] = mci(list(pooled_series(d, ref, "chips").values()))
    for x in series:
        for base, key in (("fair_post_facing", "share_of_fair"), ("info_post_facing", "share_of_card")):
            if base in series and x != base:
                out[key][x] = {k: ratio_ci(series[x][k], series[base][k]) for k in ["pooled", *SETS]}
    for x, y in (("info_post_facing", "fair_post_facing"), ("fair_post_facing", "pop_post_facing")):
        if x in series and y in series:
            out["pairs"][f"{x} - {y}"] = {k: mci([series[x][k][t] - series[y][k][t] for t in series[x][k]])
                                          for k in ["pooled", *SETS, *FIELDS_W1]}
    json.dump(out, open(a.out, "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
