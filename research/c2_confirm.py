"""Decision rule for the frozen C2 two-size sizing confirmation (experiments/c2_mixed_sizing_prereg.md).

Reads the outputs the pre-registration names and applies its three gates exactly; nothing here is tuned.

    PYTHONPATH=. python research/c2_confirm.py \
        --gate results/c2_l1_9906.json --probes results/c2_l1_9906_probes.json \
        --x-cand results/c2_exploit_mix_9907.json --x-ref results/c2_exploit_ref_9907.json \
        --out results/c2_decision.json
"""
from __future__ import annotations

import argparse
import json

PAYOUT_POOLED_MARGIN = 0.02   # buy-ins; Level 1 contract (frozen 21 Dec 13:28)
PAYOUT_FIELD_MARGIN = 0.05    # buy-ins; Level 1 contract
X1_CHIPS_CEILING = 2.0        # bb per SNG, pooled upper 95% bound of what X1 costs the candidate
X1_PAYOUT_CEILING = 0.02      # buy-ins, pooled upper 95% bound of what X1 costs the candidate
X1_CHIPS_MEAN_LIMIT = 1.0     # bb per SNG, pooled point estimate (amendment 1, 21 Dec 23:38)
MIX_BAND = (0.45, 0.55)       # share of half-pot among half-pot + pot-size first bets (reported, not gating)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True)
    ap.add_argument("--probes", required=True)
    ap.add_argument("--x-cand", required=True)
    ap.add_argument("--x-ref", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    g, p = json.load(open(a.gate)), json.load(open(a.probes))
    xc, xr = json.load(open(a.x_cand)), json.load(open(a.x_ref))

    pooled = g["pooled"]["payout"]
    fields = {f: v["payout_diff"] for f, v in g["fields"].items()}
    g1 = {"pooled_payout_diff": pooled, "pooled_lower_above_minus_margin": pooled["ci95"][0] > -PAYOUT_POOLED_MARGIN,
          "fields": fields,
          "every_field_lower_above_minus_margin": all(v["ci95"][0] > -PAYOUT_FIELD_MARGIN for v in fields.values())}
    g1["pass"] = g1["pooled_lower_above_minus_margin"] and g1["every_field_lower_above_minus_margin"]

    x1 = xc["pooled"]["x1"]
    g2 = {"P1_pass": p["pooled"]["P1"]["pass"], "P1": p["pooled"]["P1"],
          "x1_cost_chips": x1["chips"], "x1_cost_payout": x1["payout"],
          "x1_chips_upper_below_ceiling": x1["chips"]["ci95"][1] < X1_CHIPS_CEILING,
          "x1_payout_upper_below_ceiling": x1["payout"]["ci95"][1] < X1_PAYOUT_CEILING,
          "x1_chips_mean_below_1bb": x1["chips"]["diff"] < X1_CHIPS_MEAN_LIMIT,
          "reference_x1_same_seed": xr["pooled"]["x1"], "x2_cost_candidate": xc["pooled"].get("x2"),
          "x2_cost_reference": xr["pooled"].get("x2")}
    g2["pass"] = (g2["P1_pass"] and g2["x1_chips_upper_below_ceiling"] and g2["x1_payout_upper_below_ceiling"]
                  and g2["x1_chips_mean_below_1bb"])

    bins = p["pooled"]["P1"]["bins"]
    nh, np_ = bins.get("0.4-0.6", {}).get("n", 0), bins.get("0.85-1.15", {}).get("n", 0)
    share = nh / max(1, nh + np_)
    g3 = {"pooled_chips_diff_bb": g["pooled"]["chips"], "gate": "none: reported as a trade-off",
          "fields_chips": {f: v.get("chips_diff_bb") for f, v in g["fields"].items()}}
    mix = {"half_pot_share": round(share, 4), "within_band": MIX_BAND[0] <= share <= MIX_BAND[1],
           "P2_pass": p["pooled"].get("P2", {}).get("pass"), "P3_pass_for_info": p["pooled"].get("P3", {}).get("pass")}
    res = {"G1_payout_non_inferiority": g1, "G2_exploitability": g2, "G3_chips": g3, "mix_audit": mix,
           "verdict": "CONFIRMED as best sizing candidate (not promoted; user decides)" if g1["pass"] and g2["pass"]
           else "NOT CONFIRMED", "note": "No tuning on these results. A failure is diagnosed and becomes a new candidate."}
    print(json.dumps({k: (v["pass"] if isinstance(v, dict) and "pass" in v else v) for k, v in res.items()}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
