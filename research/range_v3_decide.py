"""Apply the frozen gates of experiments/range_v3_prereg.md to the two held-out outputs (written before they ran).

    PYTHONPATH=. python research/range_v2_decide.py --m5 results/range_v3_heldout_m5_9912.json \
        --m7 results/range_v3_heldout_m7_9913.json --out results/range_v3_decision.json
"""
from __future__ import annotations

import argparse
import json

HELDOUT = ("human", "adv:sizer", "adv:randomiser", "adv:adapter", "adv:mistake")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m5", required=True)
    ap.add_argument("--m7", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    R = {"m5": json.load(open(a.m5)), "m7": json.load(open(a.m7))}
    errs = []
    for k, seed, fs in (("m5", 9912, "heldout_m5"), ("m7", 9913, "heldout_m7")):
        r = R[k]
        if (r["seed"], r["fieldset"], r["blocks"], r["tune"], r["configs"]["V"]) != (seed, fs, 10, False,
                                                                               [0.995, [0.4, 0.3, 0.2, 0.1]]):
            errs.append(f"{k}: run settings differ from the pre-registration")
    if errs:
        raise SystemExit("; ".join(errs))
    H = {k: r["heldout_types_only"] for k, r in R.items()}
    g1 = {k: H[k]["minus_U"]["V"] for k in H}
    g2 = {k: H[k]["minus_C"]["V"] for k in H}
    n = {k: H[k]["n"] for k in H}
    cov = {c: round(sum(H[k]["coverage"]["V"][c] * n[k] for k in H) / sum(n.values()), 3) for c in ("0.8", "0.95")}
    types = {}
    for k, r in R.items():
        for opp, v in r["by_opponent"].items():
            base = opp.split(",")[0]
            if base in HELDOUT:
                t = types.setdefault(opp, [0, 0.0])
                t[0] += v["n"]
                t[1] += v["V"] * v["n"]
    types = {o: {"n": c, "V_minus_U": round(s / c, 4)} for o, (c, s) in types.items()}
    res = {
        "G1_beats_uniform": {"values": g1, "pass": all(v["ci95"][1] < 0 for v in g1.values())},
        "G2_beats_current": {"values": g2, "pass": all(v["ci95"][1] < 0 for v in g2.values())},
        "G3_calibrated": {"coverage": cov, "pass": 0.75 <= cov["0.8"] <= 0.85 and 0.90 <= cov["0.95"] <= 1.0},
        "G4_no_type_harmed": {"types": types, "pass": all(v["V_minus_U"] <= 0.10 for v in types.values())},
        "rows": n}
    ok = all(res[g]["pass"] for g in ("G1_beats_uniform", "G2_beats_current", "G3_calibrated", "G4_no_type_harmed"))
    res["verdict"] = "ACCEPTED as the milestone-2 range model (v3)" if ok else "NOT ACCEPTED"
    print(json.dumps(res, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
