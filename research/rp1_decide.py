"""Apply the frozen RP1 decision rules (experiments/rp1_variance_prereg.md) to the seed 9920 outputs.

    PYTHONPATH=. python research/rp1_decide.py results/rp1/confirm9920_crossplay.json \
        results/rp1/confirm9920_gate.json --out results/rp1/confirm9920_decision.json
"""
from __future__ import annotations

import argparse
import json

import numpy as np

ORDER = ("allin", "board", "deal")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("crossplay")
    ap.add_argument("gate")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    X, G = json.load(open(a.crossplay)), json.load(open(a.gate))
    rep = {"estimators": {}}
    for k in ORDER:
        cz = np.array([c[k]["shift_z"] for c in X["cells"].values()])
        az = np.array([c[k]["shift_z"] for c in X["aggregate"].values()])
        cvr = np.median([c[k]["var_ratio"] for c in X["cells"].values()])
        avr = np.median([c[k]["var_ratio"] for c in X["aggregate"].values()])
        gvr = G["pooled"][k]["var_ratio"]
        gz = G["pooled"][k]["shift_z"]
        a1 = {"cell_z_sd": float(cz.std(ddof=1)), "cell_z_max_abs": float(np.abs(cz).max()),
              "aggregate_z_max_abs": float(np.abs(az).max()), "gate_pooled_z": float(gz)}
        a1["pass"] = bool(0.7 <= a1["cell_z_sd"] <= 1.3 and a1["cell_z_max_abs"] <= 4
                          and a1["aggregate_z_max_abs"] < 3 and abs(gz) < 3)
        a2 = {"cells_median_var_ratio": float(cvr), "aggregates_median_var_ratio": float(avr),
              "gate_pooled_var_ratio": float(gvr)}
        a2["pass"] = bool(cvr >= 1.2 and avr >= 1.2 and gvr >= 1.2)
        rep["estimators"][k] = {"A1_agreement": a1, "A2_gain": a2, "pass": a1["pass"] and a2["pass"]}
    passing = [k for k in ORDER if rep["estimators"][k]["pass"]]
    chosen = None
    if passing:
        best = max(rep["estimators"][k]["A2_gain"]["cells_median_var_ratio"] for k in passing)
        chosen = next(k for k in passing
                      if rep["estimators"][k]["A2_gain"]["cells_median_var_ratio"] >= 0.95 * best)
    rep["passing"], rep["chosen"] = passing, chosen or "raw"
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
