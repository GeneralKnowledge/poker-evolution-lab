"""Per-stage tournament report (grand plan M6 "Masters the whole tournament"), basic version.

For slot 0 in an SNG history file, by players left (6 down to 2):
  hands, decisions, chips won (bb) and all-in-adjusted chip EV (bb) in that stage,
  equity at stage entry: ICM equity (stored icm_before) at the first hand with k players left; if slot 0 is
  already out, its final payout.
  equity change in the stage: (equity at entry with k - 1 left) - (equity at entry with k left), with the final
  payout as the value after heads-up. These changes add up exactly to payout minus starting equity, so they are
  a fair split of the result by stage (payout itself is not additive; ICM equity at the boundaries is).
With a comparator file (same seed, blocks and rotations), every number is also reported as a paired difference
with a 95% interval over tournament blocks. ICM is a model, not the outcome: the realised payout, chip EV and
finishing-place distribution are always reported beside it (user, 21 Dec 20:49).

    PYTHONPATH=. python research/stage_report.py CAND.jsonl.gz [--comp COMP.jsonl.gz] --out results/x.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402

KS = (6, 5, 4, 3, 2)


def one(hist: dict) -> dict:
    n0 = len(hist["finish"])
    pay = hist["payout"][0]
    start = sum(hist["payout"]) / n0  # starting equity = equal share of the prize pool
    eq = {}
    r = defaultdict(float)
    for hd in hist["hands"]:
        k = len(hd["seats"])
        if 0 not in hd["entrants"]:
            break
        i = hd["entrants"].index(0)
        if k not in eq:
            eq[k] = start if k == n0 else hd["icm_before"][0]  # icm_before is indexed by entrant
        r[f"hands@{k}"] += 1
        r[f"bb@{k}"] += hd["payoffs"][i] / hd["bb"]
        r[f"adj_bb@{k}"] += hd["allin_adj"][i] / hd["bb"]
        r[f"dec@{k}"] += sum(1 for a in hd["actions"] if a[1] == i)
    for k in KS:
        eq.setdefault(k, pay)  # out before this stage: the place is already decided
    for k in KS:
        r[f"eq@{k}"] = eq[k]
        nxt = eq[k - 1] if k - 1 in eq else pay
        r[f"d_eq@{k}"] = nxt - eq[k]
    r["payout"] = pay  # realised tournament outcome (buy-ins), reported beside the ICM split
    r["chip_ev_bb"] = sum(r[f"adj_bb@{k}"] for k in KS)
    r["finish"] = hist["finish"][0]
    for place in range(1, n0 + 1):
        r[f"place_{place}"] = 1.0 if hist["finish"][0] == place else 0.0
    return dict(r)


def blocks(path: str) -> dict:
    acc = defaultdict(lambda: defaultdict(list))
    with gzip.open(path, "rt") as f:
        for line in f:
            h = json.loads(line)
            for k, v in one(h).items():
                acc[h["t"]][k].append(v)
    return {t: {k: sum(v) / len(v) for k, v in d.items()} for t, d in acc.items()}


def summary(b: dict, keys) -> dict:
    out = {}
    for k in keys:
        m, lo, hi = mean_ci([b[t].get(k, 0.0) for t in sorted(b)])
        out[k] = {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cand")
    ap.add_argument("--comp")
    ap.add_argument("--out")
    a = ap.parse_args()
    bc = blocks(a.cand)
    keys = sorted({k for v in bc.values() for k in v})
    res = {"cand": a.cand, "blocks": len(bc), "stages": summary(bc, keys)}
    if a.comp:
        br = blocks(a.comp)
        ts = sorted(set(bc) & set(br))
        d = {t: {k: bc[t].get(k, 0.0) - br[t].get(k, 0.0) for k in keys} for t in ts}
        res["comp"] = a.comp
        res["paired_diff"] = summary(d, keys)
    s = res["stages"]
    print(f"realised payout {s['payout']['mean']}  chip EV {s['chip_ev_bb']['mean']} bb  "
          + "  ".join(f"p{p} {s[f'place_{p}']['mean']}" for p in range(1, 7) if f"place_{p}" in s))
    if a.comp:
        print(f"vs comp: payout {res['paired_diff']['payout']}  chip EV {res['paired_diff']['chip_ev_bb']}")
    for k in KS:
        line = f"{k} left: hands {s.get(f'hands@{k}', {}).get('mean')}  eq at entry {s[f'eq@{k}']['mean']}  " \
               f"eq change {s[f'd_eq@{k}']['mean']}"
        if a.comp:
            line += f"  vs comp {res['paired_diff'][f'd_eq@{k}']}"
        print(line)
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
