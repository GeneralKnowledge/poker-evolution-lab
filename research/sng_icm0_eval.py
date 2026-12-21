"""SNG-ICM0 evaluation (exploratory, dev seeds 35-37, cloud CPU).

Subjects in slot 0: ICM0, its chip-EV twin (same agent deciding by chips) and E1-A (control), on the same
seeds, seats and cards, so slot 0 is compared block by block. Fields:
  e1_table  (seed 35): Random, Calling station, Tight, Aggressive, Balanced (soft; middle stage is rare)
  field     (seed 36): competent and varied: E1-A (exploitative), SHARINGAN (blueprint), tight style,
                       aggressive style, calling-heavy genome
  hu        (seed 37): heads-up freezeouts (ICM = chips there) vs E1-A and vs SHARINGAN
Histories go to --histories; results/sng/icm0_eval.json holds the numbers and digests.

    python research/sng_icm0_eval.py --port 8090 --blocks 500 --field-blocks 300 --hu-blocks 1000
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, ".")
from sng.runner import paired, run_sng  # noqa: E402

E1 = ["random", "station", "tight", "aggressive", "balanced"]
SUBJECTS = {"ICM0": "icm0", "ICM0 chip-EV twin": "icm0_chips", "E1-A (control)": "mathematical"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--blocks", type=int, default=500)
    ap.add_argument("--field-blocks", type=int, default=300)
    ap.add_argument("--hu-blocks", type=int, default=1000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--histories", default="/tmp/sng_icm0_histories")
    ap.add_argument("--out", default="results/sng/icm0_eval.json")
    ap.add_argument("--families", default="")
    a = ap.parse_args()
    S = f"sharingan:{a.port}"
    field = ["mathematical", S, "style:tight", "style:aggressive", "genome:call=-0.08,looseness=2.0"]
    fams = {
        "e1_table": (35, a.blocks, "standard", {k: [v] + E1 for k, v in SUBJECTS.items()}),
        "field": (36, a.field_blocks, "standard", {k: [v] + field for k, v in SUBJECTS.items()}),
        "hu_vs_e1a": (37, a.hu_blocks, "hu", {"ICM0": ["icm0", "mathematical"],
                                             "E1-A (control)": ["mathematical", "mathematical"]}),
        "hu_vs_sharingan": (38, a.hu_blocks, "hu", {"ICM0": ["icm0", S], "E1-A (control)": ["mathematical", S]}),
    }
    only = [f for f in a.families.split(",") if f]
    out = json.load(open(a.out)) if only and os.path.exists(a.out) else {"families": {}}
    for fname, (seed, blocks, cfg, lineups) in fams.items():
        if only and fname not in only:
            continue
        runs = {}
        for lname, lineup in lineups.items():
            hp = os.path.join(a.histories, f"{fname}__{lname.split(' ')[0]}{'_chips' if 'twin' in lname else ''}.jsonl.gz")
            r = run_sng(lineup, seed, blocks, cfg, workers=a.workers, histories=hp, progress=True)
            runs[lname] = r
            print(fname, lname, f"{r['seconds']:.0f}s", r["digest"], round(r["agents"][0]["payout_return"], 3), flush=True)
        names = list(runs)
        out["families"][fname] = {
            "seed": seed, "blocks": blocks, "config": cfg,
            "runs": {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")} for k, v in runs.items()},
            "paired_slot0": {f"{x} - {y}": paired(runs[x], runs[y], 0)
                             for i, x in enumerate(names) for y in names[i + 1:]}}
        out["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
