"""RP1 measurement: how much do all-in expectation and chance-node AIVAT shrink our SNG payout intervals?

Two designs, both measured against the lab's existing paired design (same cards for every rotation and arm):

  crossplay  B's 3v3 tables (research/crossplay.py histories): cell d_ij(t) = payout per seat of i - 1, and the
             per-agent aggregate S_i(t) = mean over j of d_ij(t)
  gate       Level 1 gate pairs (research/level1_gate.py histories): per field, slot-0 payout of the candidate
             minus the comparator on the same block; pooled = the gate's 0.5 / 0.5 weighting

For each estimator (raw, allin, board, deal; research/aivat.py) and each statistic:
  variance ratio  var(raw block values) / var(estimator block values) = effective sample-size multiplier
                  (blocks needed for the same interval shrink by this factor)
  CI width ratio  sqrt of the above
  agreement       estimator mean - raw mean, interval over blocks (paired), and its z-score

    PYTHONPATH=. python research/rp1_variance.py corrections /home/user/xplay/dev360/*.jsonl.gz
    PYTHONPATH=. python research/rp1_variance.py crossplay /home/user/xplay/dev360 --out results/rp1/dev360.json
    PYTHONPATH=. python research/rp1_variance.py gate /home/user/xplay/l1_361 --seed 361 --cand e1b_hu_sc \
        --comp mathematical --out results/rp1/gate361.json
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import multiprocessing as mp
import os
import sys

import numpy as np

sys.path.insert(0, ".")
from research.aivat import PARAMS, estimates, file_corrections  # noqa: E402

EST = ("raw", "allin", "board", "deal")


def cache_path(hist: str) -> str:
    return hist + ".aivat.json"


def _one(path):
    out = cache_path(path)
    if os.path.exists(out):
        return path, "cached"
    rows = file_corrections(path)
    json.dump({"params": PARAMS, "rows": rows}, open(out + ".part", "w"))
    os.replace(out + ".part", out)
    return path, "done"


def corrections(paths, workers):
    """Corrections for every history file, one file per worker process (cached next to the history)."""
    with mp.get_context("fork").Pool(workers) as pool:
        for k, (p, s) in enumerate(pool.imap_unordered(_one, paths), 1):
            print(f"[{k}/{len(paths)}] {s} {os.path.basename(p)}", flush=True)


def load(hist: str):
    """t -> {estimator: [per-entrant value, mean over rotations]}."""
    d = json.load(open(cache_path(hist)))
    assert d["params"] == PARAMS, "corrections were computed with other parameters"
    by_t: dict = {}
    for t, r, rows in d["rows"]:
        by_t.setdefault(t, []).append([estimates(x) for x in rows])
    out = {}
    for t, rots in by_t.items():
        n = len(rots[0])
        out[t] = {k: [sum(rot[e][k] for rot in rots) / len(rots) for e in range(n)] for k in EST}
    return out


def stat_report(vals: dict) -> dict:
    """vals[estimator] = array of block values -> variance ratios and agreement."""
    raw = np.asarray(vals["raw"])
    T = len(raw)
    vr = raw.var(ddof=1)
    rep = {"blocks": T, "raw": {"mean": float(raw.mean()), "half95": float(1.96 * math.sqrt(vr / T))}}
    for k in EST[1:]:
        x = np.asarray(vals[k])
        v = x.var(ddof=1)
        diff = x - raw
        se = diff.std(ddof=1) / math.sqrt(T)
        rep[k] = {"mean": float(x.mean()), "half95": float(1.96 * math.sqrt(v / T)),
                  "var_ratio": float(vr / v) if v > 0 else None,
                  "ci_width_ratio": float(math.sqrt(vr / v)) if v > 0 else None,
                  "shift": float(diff.mean()), "shift_se": float(se),
                  "shift_z": float(diff.mean() / se) if se > 0 else 0.0}
    return rep


def summarise(stats: dict) -> dict:
    """Median variance ratio and agreement z-scores over many statistics."""
    out = {}
    for k in EST[1:]:
        vr = [s[k]["var_ratio"] for s in stats.values() if s[k]["var_ratio"]]
        z = [s[k]["shift_z"] for s in stats.values()]
        out[k] = {"n_stats": len(vr), "var_ratio_median": float(np.median(vr)),
                  "var_ratio_q25_q75": [float(np.percentile(vr, 25)), float(np.percentile(vr, 75))],
                  "ci_width_ratio_median": float(np.median(np.sqrt(vr))),
                  "shift_z_sd": float(np.std(z, ddof=1)) if len(z) > 1 else None,
                  "shift_z_max_abs": float(np.max(np.abs(z)))}
    return out


def crossplay(hist_dir: str) -> dict:
    from research.crossplay import ROSTER_V1, safe
    names = list(ROSTER_V1)
    files = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            p = glob.glob(os.path.join(hist_dir, f"*_{safe(ROSTER_V1[names[i]])}__{safe(ROSTER_V1[names[j]])}.jsonl.gz"))
            if p:
                files[(i, j)] = p[0]
    cells, agg = {}, {n: {k: None for k in EST} for n in names}
    D = {}
    for (i, j), p in files.items():
        blocks = load(p)
        ts = sorted(blocks)
        for k in EST:
            a = np.array([sum(blocks[t][k][e] for e in (0, 2, 4)) / 3 - 1.0 for t in ts])
            D[(i, j, k)], D[(j, i, k)] = a, -a
        cells[f"{names[i]} v {names[j]}"] = stat_report({k: D[(i, j, k)] for k in EST})
    n = len(names)
    present = sorted({i for i, _ in files} | {j for _, j in files})
    for i in present:
        others = [j for j in present if j != i and ((i, j, "raw") in D)]
        agg[names[i]] = stat_report({k: np.mean([D[(i, j, k)] for j in others], axis=0) for k in EST})
    agg = {k: v for k, v in agg.items() if v.get("raw") is not None and isinstance(v["raw"], dict)}
    return {"design": "crossplay 3v3", "pairs": len(files), "agents": n,
            "cells": cells, "aggregate": agg,
            "summary": {"cells": summarise(cells), "aggregate": summarise(agg)}}


def gate(hist_dir: str, seed: int, cand: str, comp: str) -> dict:
    from research.level1_fields import FIELDS
    from research.level1_gate import GROUPS
    C, R = (s.replace(":", "_").replace(",", "_") for s in (cand, comp))
    fields, pooled = {}, {k: {} for k in EST}
    for f in FIELDS:
        bc = load(os.path.join(hist_dir, f"{seed}_{f}_{C}.jsonl.gz"))
        br = load(os.path.join(hist_dir, f"{seed}_{f}_{R}.jsonl.gz"))
        ts = sorted(set(bc) & set(br))
        g = "original" if f in GROUPS["original"] else "league"
        w = 0.5 / len(GROUPS[g])
        vals = {k: np.array([bc[t][k][0] - br[t][k][0] for t in ts]) for k in EST}
        fields[f] = stat_report(vals)
        for k in EST:
            for t, v in zip(ts, vals[k]):
                pooled[k][t] = pooled[k].get(t, 0.0) + w * v
    pooled_rep = stat_report({k: np.array([pooled[k][t] for t in sorted(pooled[k])]) for k in EST})
    return {"design": "Level 1 gate pair", "cand": cand, "comp": comp, "seed": seed, "fields": fields,
            "pooled": pooled_rep, "summary": {"fields": summarise(fields)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["corrections", "crossplay", "gate"])
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--cand")
    ap.add_argument("--comp")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.mode == "corrections":
        corrections(sorted(a.paths), a.workers)
        return
    rep = crossplay(a.paths[0]) if a.mode == "crossplay" else gate(a.paths[0], a.seed, a.cand, a.comp)
    rep["params"] = PARAMS
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps(rep["summary"], indent=1))
    if "pooled" in rep:
        print(json.dumps(rep["pooled"], indent=1))


if __name__ == "__main__":
    main()
