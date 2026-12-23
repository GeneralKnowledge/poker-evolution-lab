"""Decision rule for the frozen C3 shove-response confirmation (experiments/c3_shove_response_prereg.md).

    PYTHONPATH=. python research/c3_confirm.py --gate results/c3_l1_9908.json --grid results/c3_grid_9909.json \
        --out results/c3_decision.json
"""
from __future__ import annotations

import argparse
import json
import sys

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402

PAYOUT_POOLED_MARGIN = 0.02
PAYOUT_FIELD_MARGIN = 0.05
REF, CAND = "e1b_hu", "e1b_hu_sc"


EXPECTED_FIELDS = 9
EXPECTED_ROWS = 720


def check_inputs(g, grid):
    """Refuse a verdict on incomplete or wrong inputs. Full metadata/history checks: research/c3_verify_inputs.py."""
    errs = []
    if (g.get("cand"), g.get("comparator")) != (CAND, REF):
        errs.append(f"gate compares {g.get('cand')} with {g.get('comparator')}")
    if len(g.get("fields", {})) != EXPECTED_FIELDS:
        errs.append(f"gate has {len(g.get('fields', {}))} fields, expected {EXPECTED_FIELDS}")
    rows = grid.get("rows", [])
    ids = {(r["scenario"], r["hero_seat"], r["hand"], r["ante_bb"], r["stage"], r["opponents"]) for r in rows}
    if len(rows) != EXPECTED_ROWS or len(ids) != EXPECTED_ROWS:
        errs.append(f"grid has {len(rows)} rows / {len(ids)} unique situations, expected {EXPECTED_ROWS}")
    if any(set(r["agents"]) != {REF, CAND} for r in rows):
        errs.append("a grid row lacks one of the two agents or has another")
    if errs:
        raise SystemExit("inputs refused: " + "; ".join(errs))


def ci(v):
    m, lo, hi = mean_ci(v)
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)], "n": len(v)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True)
    ap.add_argument("--grid", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    g, grid = json.load(open(a.gate)), json.load(open(a.grid))
    check_inputs(g, grid)  # added after the confirmation ran (review 22 Dec); the confirmation inputs pass it
    pooled = g["pooled"]["payout"]
    fields = {f: v["payout_diff"] for f, v in g["fields"].items()}
    g1 = {"pooled_payout_diff": pooled, "fields": fields,
          "pooled_ok": pooled["ci95"][0] > -PAYOUT_POOLED_MARGIN,
          "every_field_ok": all(v["ci95"][0] > -PAYOUT_FIELD_MARGIN for v in fields.values())}
    g1["pass"] = g1["pooled_ok"] and g1["every_field_ok"]
    rows = grid["rows"]
    d_icm = [r["agents"][CAND]["regret_icm"] - r["agents"][REF]["regret_icm"] for r in rows]
    d_chips = [r["agents"][CAND]["regret_chips_bb"] - r["agents"][REF]["regret_chips_bb"] for r in rows]
    g2 = {"icm_regret_diff": ci(d_icm), "ref_icm_regret": ci([r["agents"][REF]["regret_icm"] for r in rows]),
          "cand_icm_regret": ci([r["agents"][CAND]["regret_icm"] for r in rows]),
          "clear_mistakes": {s: sum(r["agents"][s]["clear_mistake"] for r in rows) for s in (REF, CAND)}}
    g2["pass"] = g2["icm_regret_diff"]["ci95"][1] < 0
    g3 = {"chips_regret_diff_bb": ci(d_chips), "sng_chips_diff_bb": g["pooled"]["chips"],
          "fields_chips": {f: v.get("chips_diff_bb") for f, v in g["fields"].items()}, "gate": "reported"}
    g4 = {"probes_no_worse_than_reference": g["checks"].get("probes_non_inferior"), "probes": g["probes"]}
    g4["pass"] = bool(g4["probes_no_worse_than_reference"])
    ok = g1["pass"] and g2["pass"] and g4["pass"]
    res = {"G1_payout_non_inferiority": g1, "G2_situation_regret": g2, "G3_chips": g3, "G4_probes": g4,
           "verdict": "CONFIRMED as a candidate (not promoted; user decides)" if ok else "NOT CONFIRMED",
           "note": "No tuning on these results."}
    print(json.dumps({k: (v["pass"] if isinstance(v, dict) and "pass" in v else v) for k, v in res.items()}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
