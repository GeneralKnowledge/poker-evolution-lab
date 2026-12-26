"""Report for T1 attribution stage 2 (experiments/gate/t1_attr_stage2.json): each arm minus plain T1-icm, paired
per tournament block, raw payout (buy-ins/SNG) and all-in-adjusted chips (bb/SNG), per field and pooled over the
nine Level 1 fields (equal field weights; interval from the per-block pooled series).

    PYTHONPATH=. python research/t1_swap_report.py --hist /home/user/t1s2 --seed 440
"""
from __future__ import annotations

import argparse
import json
import statistics as stx

from research.level1_fields import FIELDS
from research.w3_swap_report import per_block

ARMS = ["L1.1", "t1swap_pre_all", "t1swap_hu", "t1swap_weakshove"]


def ci(xs):
    m = stx.mean(xs)
    h = 1.96 * stx.stdev(xs) / len(xs) ** 0.5
    return m, m - h, m + h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--json")
    ap.add_argument("--arms", default=",".join(ARMS))
    a = ap.parse_args()
    fields = list(FIELDS) + ["t1"]
    base = {f: per_block(a.hist, a.seed, f, "T1-icm") for f in fields}
    out = {}
    for arm in a.arms.split(","):
        out[arm] = {}
        pooled = {"raw": {}, "chips": {}}
        for f in fields:
            b = per_block(a.hist, a.seed, f, arm)
            if not b or not base[f]:
                continue
            ts = sorted(set(b) & set(base[f]))
            for k in ("raw", "chips"):
                d = [b[t][k] - base[f][t][k] for t in ts]
                out[arm].setdefault(f, {})[k] = ci(d)
                out[arm][f]["identical_blocks"] = sum(1 for t in ts if b[t] == base[f][t])
                if f in FIELDS:
                    for t, x in zip(ts, d):
                        pooled[k].setdefault(t, []).append(x)
        for k in ("raw", "chips"):
            series = [stx.mean(v) for v in pooled[k].values() if len(v) == len(FIELDS)]
            if len(series) > 1:
                out[arm].setdefault("POOLED L1", {})[k] = ci(series)
    for arm, rows in out.items():
        print(f"\n{arm} minus T1-icm")
        for f, r in rows.items():
            m, lo, hi = r["raw"]
            print(f"  {f:14s} payout {m:+.3f} [{lo:+.3f},{hi:+.3f}]  chips {r['chips'][0]:+6.1f}"
                  + (f"  identical blocks {r['identical_blocks']}" if "identical_blocks" in r else ""))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
