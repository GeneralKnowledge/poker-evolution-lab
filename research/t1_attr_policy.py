"""Cross-fitted policy-change gains from the counterfactual rows (research/t1_attr_cf.py): what L1.1 would gain
per tournament by choosing, per cell (players left x depth band x hand-strength decile), the alternative with
the best rollout value. The choice is made on half of the blocks and scored on the other half (and vice versa),
so noise does not count as gain. Rollouts use the actual cards of every player only to SCORE a policy over
many decisions; a cell's policy depends only on what L1.1 can see (players left, depth, its own hand).

    python research/t1_attr_policy.py results/t1attr/cf_icm.jsonl.gz --out results/t1attr/policy_icm.json
"""
import argparse
import gzip
import json
from collections import defaultdict

import numpy as np


def mean(vs, c):
    return float(np.mean([v[c] for v in vs]))


def cell(r):
    left = "2" if r["left"] == 2 else "3" if r["left"] == 3 else "4-6"
    return (r["kind"], left, r["band"], min(9, int(r["pct"] * 10)))


def gains(rows, comp, kinds, alts_ok=None):
    blocks = sorted({r["t"] for r in rows})
    half = {b: i % 2 for i, b in enumerate(blocks)}
    by = defaultdict(list)
    for r in rows:
        if r["kind"] in kinds:
            by[cell(r)].append(r)
    per_block = defaultdict(float)
    by_group = defaultdict(lambda: defaultdict(float))
    chosen_alt = {}
    for c, rs in by.items():
        names = set.intersection(*(set(r["vals"]) for r in rs))
        if alts_ok:
            names &= alts_ok
        if not names:
            continue
        for h in (0, 1):
            fit = [r for r in rs if half[r["t"]] == h]
            if not fit:
                continue
            best = max(names, key=lambda nm: sum(mean(r["vals"][nm], comp) - mean(r["vals"][r["chosen"]], comp)
                                                 for r in fit))
            # keep the chosen action unless the alternative wins on the fitting half
            fit_gain = sum(mean(r["vals"][best], comp) - mean(r["vals"][r["chosen"]], comp) for r in fit)
            chosen_alt[(c, h)] = best if fit_gain > 0 else "as is"
            for r in rs:
                if half[r["t"]] == 1 - h and fit_gain > 0:
                    g = mean(r["vals"][best], comp) - mean(r["vals"][r["chosen"]], comp)
                    per_block[r["t"]] += g
                    by_group[(c[0], c[1], c[2])][r["t"]] += g
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(blocks), size=(2000, len(blocks)))

    def summ(d):
        x = np.array([d.get(b, 0.0) for b in blocks]) / 6  # per tournament (6 rotations per block)
        bs = x[idx].mean(1)
        return {"per_tournament": float(x.mean()), "per_seat_B_units": float(x.mean() / 3),
                "ci": [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))]}

    return {"total": summ(per_block), "by_group": {" ".join(k): summ(v) for k, v in sorted(by_group.items())},
            "switches": {f"{c[0]} {c[1]} {c[2]} d{c[3]} half{h}": v for (c, h), v in sorted(chosen_alt.items())
                         if v != "as is"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [json.loads(x) for x in gzip.open(a.path, "rt")]
    out = {}
    for comp, cname in ((1, "payout_icm"), (0, "chips_bb")):
        out[f"hu_button {cname}"] = gains(rows, comp, {"hu_button"})
        out[f"hu_button shove-or-as-is {cname}"] = gains(rows, comp, {"hu_button"}, alts_ok={"allin"})
        out[f"facing_t1 {cname}"] = gains(rows, comp, {"facing_t1"})
        if any(r["kind"] == "first_in" for r in rows):
            out[f"first_in {cname}"] = gains(rows, comp, {"first_in"})
            out[f"first_in shove-or-as-is {cname}"] = gains(rows, comp, {"first_in"}, alts_ok={"allin"})
    json.dump(out, open(a.out, "w"), indent=1)
    for k, v in out.items():
        t = v["total"]
        print(f"{k:40s} per tournament {t['per_tournament']:+.4f} [{t['ci'][0]:+.4f},{t['ci'][1]:+.4f}] "
              f"(B per-seat units {t['per_seat_B_units']:+.4f})")
        for g, s in v["by_group"].items():
            print(f"    {g:28s} {s['per_tournament']:+.4f} [{s['ci'][0]:+.4f},{s['ci'][1]:+.4f}]")


if __name__ == "__main__":
    main()
