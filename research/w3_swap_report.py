"""W3 swap report: every arm vs L1.1 on the same seed, deals and rotations (paired per block), per field and with
the Level 1 pooling. Payout uses the luck-removed per-hand values of research/w1_attr.py when scored (board+deal
AIVAT, unbiased), else the raw payout; chips are all-in adjusted bb per SNG.

    PYTHONPATH=. python research/w3_swap_report.py --hist /home/user/w1/d381 --seed 381 --out results/w1/swap_381.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from research.level1_fields import FIELDS  # noqa: E402
from research.w1_attr import GROUPS  # noqa: E402

FIELDS_W1 = list(FIELDS) + ["t1"]


def per_block(hist, seed, field, arm):
    p = os.path.join(hist, f"{seed}_{field}_{arm}.jsonl.gz")
    if not os.path.exists(p):
        return None
    sc = p + ".w1.json"
    rows = json.load(open(sc)) if os.path.exists(sc) else None
    acc = defaultdict(lambda: [0.0, 0.0, 0.0, 0])
    with gzip.open(p, "rt") as f:
        for k, line in enumerate(f):
            h = json.loads(line)
            a = acc[h["t"]]
            a[0] += h["payout"][0] - 1.0
            a[1] += sum(hd["allin_adj"][hd["entrants"].index(0)] / hd["bb"] for hd in h["hands"] if 0 in hd["entrants"])
            a[2] += sum(x["d"] - x["luck"] for x in rows[k]["hands"]) if rows else h["payout"][0] - 1.0
            a[3] += 1
    return {t: {"raw": v[0] / v[3], "chips": v[1] / v[3], "aivat": v[2] / v[3]} for t, v in acc.items()}


def mci(xs):
    n = len(xs)
    m = sum(xs) / n
    h = 1.96 * math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1) / n)
    return [round(m, 4), round(m - h, 4), round(m + h, 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--arms", default="T1-icm,swap_post_facing,swap_post_free,swap_post_all,swap_pre_all")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ref = {f: per_block(a.hist, a.seed, f, "L1.1") for f in FIELDS_W1}
    out = {"seed": a.seed, "ref": "L1.1", "arms": {}}
    for arm in a.arms.split(","):
        d = {f: per_block(a.hist, a.seed, f, arm) for f in FIELDS_W1}
        if not all(d[f] for f in FIELDS):
            continue
        res = {}
        for f in FIELDS_W1:
            if not d[f]:
                continue
            ts = sorted(set(d[f]) & set(ref[f]))
            res[f] = {m: mci([d[f][t][m] - ref[f][t][m] for t in ts]) for m in ("aivat", "raw", "chips")}
        ts = sorted(set.intersection(*[set(d[f]) for f in FIELDS]))
        pooled = {}
        for m in ("aivat", "raw", "chips"):
            xs = []
            for t in ts:
                def pv(src):
                    return 0.5 * sum(src[f][t][m] for f in GROUPS["original"]) / 3 + \
                        0.5 * sum(src[f][t][m] for f in GROUPS["league"]) / 6
                xs.append(pv(d) - pv(ref))
            pooled[m] = mci(xs)
        out["arms"][arm] = {"pooled": pooled, "fields": res}
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    for arm, r in out["arms"].items():
        print(arm, "pooled", r["pooled"])
        for f, v in r["fields"].items():
            print("   %-14s aivat %s raw %s chips %s" % (f, v["aivat"], v["raw"], v["chips"]))


if __name__ == "__main__":
    main()
