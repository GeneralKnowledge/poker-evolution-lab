"""Stage attribution for the HU CFR screen (user, 21 December 18:04).

Payout value is not additive across stages, so two separate records for the candidate (entrant 0):
1. realised chips (also in big blinds) and decision counts by players left (6..2);
2. estimated tournament equity (ICM, from the stored icm_before) at the first hand with k players left
   (0 if already out), next to the final payout.
Paired arm differences over blocks (tournament index t, all rotations averaged), 95% normal CIs.

    PYTHONPATH=. python research/cfr_hu_stages.py --hist-dir /home/user/dis/cfr_hu --seed 45 --out results/cfr_hu_stages_45.json
"""
import argparse
import glob
import gzip
import json
import math
import os
from collections import defaultdict

from research.cfr_hu_screen import ARMS, PAIRS

KS = (5, 4, 3, 2)


def one(hist):
    seat = hist["seating"].index(0)
    r = {f"eq@{k}": 0.0 for k in KS}
    for n in range(2, 7):
        r[f"chips@{n}"] = r[f"bb@{n}"] = r[f"dec@{n}"] = 0.0
    first = set()
    for hd in hist["hands"]:
        n = len(hd["seats"])
        if 0 not in hd["entrants"]:
            break
        i = hd["entrants"].index(0)
        if n in KS and n not in first:
            first.add(n)
            r[f"eq@{n}"] = hd["icm_before"][seat]
        r[f"chips@{n}"] += hd["payoffs"][i]
        r[f"bb@{n}"] += hd["payoffs"][i] / hd["bb"]
        r[f"dec@{n}"] += sum(1 for a in hd["actions"] if a[1] == i)
    r["payout"] = hist["payout"][0]
    return r


def blocks(path):
    acc = defaultdict(lambda: defaultdict(list))
    with gzip.open(path, "rt") as f:
        for line in f:
            h = json.loads(line)
            for k, v in one(h).items():
                acc[h["t"]][k].append(v)
    return {t: {k: sum(v) / len(v) for k, v in d.items()} for t, d in acc.items()}


def ci(xs):
    m = sum(xs) / len(xs)
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1))
    h = 1.96 * sd / math.sqrt(len(xs))
    return [round(m, 4), round(m - h, 4), round(m + h, 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist-dir", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--tag", default="six")
    ap.add_argument("--out")
    a = ap.parse_args()
    fields = sorted({os.path.basename(p).split("_", 2)[2].rsplit("_", 1)[0]
                     for p in glob.glob(os.path.join(a.hist_dir, f"{a.seed}_{a.tag}_*_A.jsonl.gz"))})
    out = {}
    for fld in fields:
        b = {arm: blocks(os.path.join(a.hist_dir, f"{a.seed}_{a.tag}_{fld}_{arm}.jsonl.gz")) for arm in ARMS}
        keys = list(next(iter(b["A"].values())))
        res = {"mean": {arm: {k: round(sum(d[t][k] for t in d) / len(d), 4) for k in keys} for arm, d in b.items()},
               "paired": {}}
        for x, y in PAIRS:
            ts = sorted(set(b[x]) & set(b[y]))
            res["paired"][f"{x} - {y}"] = {k: ci([b[x][t][k] - b[y][t][k] for t in ts]) for k in keys}
        out[fld] = res
        p = res["paired"]["B - A"]
        print(fld, "B-A eq@2", p["eq@2"], "payout", p["payout"], "bb@2", p["bb@2"], flush=True)
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
