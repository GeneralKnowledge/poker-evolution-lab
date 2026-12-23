"""Apply the frozen P1 verdict (experiments/p1_allin_range_prereg.md) exactly as written. No tuning, no options.

    PYTHONPATH=. python research/p1_confirm.py --out results/p1/confirm_verdict.json
"""
from __future__ import annotations

import argparse
import json
import math
import random

CAND, REF = "e1b_hu_ar:0.4", "e1b_hu_sc"
F = {"gate": "results/p1/confirm_9916.json", "heldout": "results/p1/confirm_9917_m5h.json",
     "expl_cand": "results/p1/confirm_9918_expl_cand.json", "expl_ref": "results/p1/confirm_9918_expl_ref.json",
     "range": "results/p1/confirm_9919_range.json"}


def boot_mean_ci(xs, reps=2000, seed=13):
    rng = random.Random(seed)
    n = len(xs)
    ms = sorted(sum(xs[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return sum(xs) / n, [ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    g = json.load(open(F["gate"]))
    assert g["cand"] == CAND and g["seed"] == 9916 and g["blocks"] == 600, "wrong gate run"
    pooled = g["pooled"]["payout"]
    fields_lb = {f: v["payout_diff"]["ci95"][0] for f, v in g["fields"].items()}
    v = {"G1_noninferior": {"pooled_lb": pooled["ci95"][0], "every_field_noninferior": g["checks"]["every_field_non_inferior"],
                            "pass": pooled["ci95"][0] > -0.02 and g["checks"]["every_field_non_inferior"]},
         "G1b_improvement": {"pooled": pooled, "pass": pooled["ci95"][0] > 0}}
    # G2 range calibration on a fresh seed
    r = json.load(open(F["range"]))
    v["G2_range"] = {"bias_corr": r["all"]["bias_corr"], "bias_ci": r["ci"]["bias_corr"], "mse_gain_ci": r["ci"]["mse_gain"],
                     "pass": abs(r["all"]["bias_corr"]) <= 0.03 and r["ci"]["mse_gain"][1] < 0}
    # G3 exploiters: paired by block (same seed, same deals), candidate's extra cost vs L1.1's
    ec, er = json.load(open(F["expl_cand"])), json.load(open(F["expl_ref"]))
    assert ec["target"] == CAND and er["target"] == REF and ec["seed"] == er["seed"] == 9918
    g3 = {}
    for x in ec["block_losses"]:
        d = [c - t for c, t in zip(ec["block_losses"][x]["payout"], er["block_losses"][x]["payout"])]
        assert len(d) == len(er["block_losses"][x]["payout"])
        m, ci = boot_mean_ci(d)
        g3[x] = {"extra_cost": round(m, 4), "ci95": [round(ci[0], 4), round(ci[1], 4)], "pass": ci[1] <= 0.02}
    v["G3_exploiters"] = {**g3, "pass": all(x["pass"] for x in g3.values())}
    # reported, no pass mark
    v["reported"] = {"chips": g["pooled"]["chips"], "probes": g.get("probes"), "slice_failures": g.get("slice_failures"),
                     "fields": {f: g["fields"][f].get("payout_diff") for f in g["fields"]}}
    try:
        h = json.load(open(F["heldout"]))
        v["reported"]["unfamiliar_fields"] = {f: h["fields"][f].get("payout_diff") for f in h["fields"]}
    except FileNotFoundError:
        v["reported"]["unfamiliar_fields"] = "missing"
    if v["G1_noninferior"]["pass"] and v["G1b_improvement"]["pass"] and v["G2_range"]["pass"] and v["G3_exploiters"]["pass"]:
        verdict = "CONFIRMED: improvement over L1.1"
    elif v["G1_noninferior"]["pass"] and v["G2_range"]["pass"] and v["G3_exploiters"]["pass"]:
        verdict = "NON-INFERIOR ONLY: no improvement shown"
    else:
        verdict = "NOT CONFIRMED"
    v["verdict"] = verdict
    json.dump(v, open(a.out, "w"), indent=1)
    print(json.dumps(v, indent=1))


if __name__ == "__main__":
    main()
