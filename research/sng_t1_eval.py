"""SNG-T1 evaluation: tournament policies in slot 0 against the same tables as ICM0 (paired seats and cards).

Tables (no SHARINGAN, so it runs without the 28 GB server):
  e1_table  Random, Calling station, Tight, Aggressive, Balanced
  field     E1-A, ICM0, tight style, aggressive style, calling-heavy genome (middle stage happens here)
  hu        heads-up vs ICM0 (winner takes all)

--monitor: one checkpoint vs ICM0 on a monitor seed (in-training progress only; prints one JSON line).
Otherwise: every --subject NAME=SPEC vs the reference (ICM0) on dev seeds, written to --out.

    python research/sng_t1_eval.py --seed 39 --blocks 200 --subject BC=sngnet:training/runs/sng_bc/bc.npz ...
"""
import argparse
import json
import sys

sys.path.insert(0, ".")
from sng.runner import paired, run_sng  # noqa: E402

E1 = ["random", "station", "tight", "aggressive", "balanced"]
FIELD = ["mathematical", "icm0", "style:tight", "style:aggressive", "genome:call=-0.08,looseness=2.0"]
TABLES = {"e1_table": ("standard", E1), "field": ("standard", FIELD), "hu": ("hu", ["icm0"])}


def evaluate(subjects: dict, seed: int, blocks: int, workers: int, tables=TABLES, hu_blocks=None) -> dict:
    out = {}
    for k, (tname, (cfg, opps)) in enumerate(tables.items()):
        s = seed + k
        b = hu_blocks if (tname == "hu" and hu_blocks) else blocks
        runs = {name: run_sng([spec] + opps, s, b, cfg, workers=workers) for name, spec in subjects.items()}
        ref = list(subjects)[0]
        fam = {"seed": s, "blocks": b, "config": cfg, "opponents": opps,
               "payout_return": {n: round(r["agents"][0]["payout_return"], 4) for n, r in runs.items()},
               "ci95": {n: [round(x, 4) for x in r["agents"][0]["payout_return_ci95"]] for n, r in runs.items()},
               "by_stage_equity": {n: {st: round(v["equity_per_tournament"], 4)
                                       for st, v in r["agents"][0]["by_stage"].items()} for n, r in runs.items()},
               "digests": {n: r["digest"] for n, r in runs.items()},
               "paired_vs_" + ref: {}}
        for n in list(subjects)[1:]:
            p = paired(runs[n], runs[ref])
            fam["paired_vs_" + ref][n] = {"diff": round(p["payout_return"]["diff"], 4),
                                          "ci95": [round(x, 4) for x in p["payout_return"]["ci95"]]}
        out[tname] = fam
        print(tname, json.dumps(fam["payout_return"]), json.dumps(fam["paired_vs_" + ref]), file=sys.stderr, flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=100)
    ap.add_argument("--hu-blocks", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--monitor", action="store_true")
    ap.add_argument("--ckpt")
    ap.add_argument("--subject", action="append", default=[])
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.monitor:
        if a.seed < 3000 or a.seed > 9899:
            raise SystemExit("--monitor uses monitor seeds 3000-9899")
        r = evaluate({"ICM0": "icm0", "policy": f"sngnet:{a.ckpt}"}, a.seed, a.blocks, a.workers,
                     tables={k: TABLES[k] for k in ("e1_table", "field")})
        print(json.dumps({t: {"policy": v["payout_return"]["policy"], "icm0": v["payout_return"]["ICM0"],
                              "diff": v["paired_vs_ICM0"]["policy"]} for t, v in r.items()}))
        return
    subjects = {"ICM0": "icm0"}
    subjects.update(dict(s.split("=", 1) for s in a.subject))
    r = evaluate(subjects, a.seed, a.blocks, a.workers, hu_blocks=a.hu_blocks or None)
    json.dump({"seed0": a.seed, "subjects": subjects, "tables": r}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
