"""Independent check of the C3 confirmation inputs, run BEFORE the frozen decision rule is read
(review, 22 Dec 08:55). It does not change the frozen experiment or its checker (research/c3_confirm.py);
it refuses the verdict when the inputs are incomplete or are not the pre-registered runs.

    PYTHONPATH=. python research/c3_verify_inputs.py --gate results/c3_l1_9908.json \
        --grid results/c3_grid_9909.json --hist /home/user/dis/c3_9908 --ref-grid results/c3_shove_grid_70.json

Checks: gate metadata (mode, candidate, comparator, seed 9908, 600 blocks, standard preset, Level 1 fields);
exactly the nine Level 1 fields; each of the 18 history files holds exactly 600 complete blocks; the probe file
exists, covers P1-P4 and has the comparison with the reference; grid metadata (seed 9909, 400 rollouts,
20 choices); exactly 720 rows, every situation identity once, the same identities as the dev grid; both agents
(and only them) in every row with finite regrets.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

sys.path.insert(0, ".")
from research.level1_gate import hist_path  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.runner import blocks_from_histories  # noqa: E402

GATE_META = {"mode": "candidate", "cand": "e1b_hu_sc", "comparator": "e1b_hu", "seed": 9908, "blocks": 600,
             "preset": "standard", "fieldset": "l1"}
GRID_META = {"seed": 9909, "rollouts": 400, "choices": 20}
AGENTS = {"e1b_hu", "e1b_hu_sc"}


def ident(r):
    return (r["scenario"], r["hero_seat"], r["hand"], r["ante_bb"], r["stage"], r["opponents"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", required=True)
    ap.add_argument("--grid", required=True)
    ap.add_argument("--hist", required=True)
    ap.add_argument("--ref-grid", required=True, help="dev grid (seed 70): the 720 pre-registered situations")
    ap.add_argument("--out")
    a = ap.parse_args()
    fails, info = [], {}
    g = json.load(open(a.gate))
    for k, v in GATE_META.items():
        if g.get(k) != v:
            fails.append(f"gate {k} = {g.get(k)!r}, expected {v!r}")
    if set(g.get("fields", {})) != set(FIELDS) or len(FIELDS) != 9:
        fails.append(f"gate fields {sorted(g.get('fields', {}))} != the nine Level 1 fields")
    for f, v in g.get("fields", {}).items():
        if not all(math.isfinite(x) for x in [v["payout_diff"]["mean"], *v["payout_diff"]["ci95"]]):
            fails.append(f"field {f}: payout_diff not finite")
    blocks = {}
    for f in FIELDS:
        for name in sorted(AGENTS):
            p = hist_path(a.hist, 9908, f, name)
            if not os.path.exists(p):
                fails.append(f"missing history {p}")
                continue
            n = sum(1 for _ in blocks_from_histories(p))
            blocks[f"{f}/{name}"] = n
            if n != 600:
                fails.append(f"{p}: {n} blocks, expected 600")
    info["history_blocks"] = blocks
    pp = a.gate.replace(".json", "_probes.json")
    if not os.path.exists(pp):
        fails.append(f"missing probe file {pp}")
    else:
        pr = json.load(open(pp))
        if not {"P1", "P2", "P3", "P4"} <= set(pr.get("pooled", {})):
            fails.append(f"probe file lacks P1-P4: {sorted(pr.get('pooled', {}))}")
        if not pr.get("vs_reference"):
            fails.append("probe file has no comparison with the reference")
        info["probes_vs_reference"] = pr.get("vs_reference")
    grid = json.load(open(a.grid))
    for k, v in GRID_META.items():
        if grid.get(k) != v:
            fails.append(f"grid {k} = {grid.get(k)!r}, expected {v!r}")
    rows = grid.get("rows", [])
    ids = [ident(r) for r in rows]
    want = {ident(r) for r in json.load(open(a.ref_grid))["rows"]}
    if len(rows) != 720:
        fails.append(f"grid has {len(rows)} rows, expected 720")
    if len(set(ids)) != len(ids):
        fails.append(f"grid has {len(ids) - len(set(ids))} duplicate situations")
    if set(ids) != want:
        fails.append(f"grid situations differ from the pre-registered set: {len(set(ids) - want)} extra, "
                     f"{len(want - set(ids))} missing")
    for r in rows:
        if set(r["agents"]) != AGENTS:
            fails.append(f"row {ident(r)} agents {sorted(r['agents'])}")
            break
        if not all(math.isfinite(r["agents"][s][k]) for s in AGENTS for k in ("regret_icm", "regret_chips_bb")):
            fails.append(f"row {ident(r)} has a non-finite regret")
            break
    res = {"pass": not fails, "failures": fails, **info, "grid_rows": len(rows), "grid_unique": len(set(ids))}
    print(json.dumps({"pass": res["pass"], "failures": fails, "grid_rows": len(rows)}, indent=1))
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
