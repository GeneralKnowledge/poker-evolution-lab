"""Frozen L1.1 alone at a Sit & Go table with five copies of SHARINGAN-1 (outside open-source 6-max AI).

SHARINGAN-1 B-local-2e10 (github.com/markokraemer/poker-sharingan, Apache-2.0; weights huggingface.co/markokraemer/
sharingan-1) is a Pluribus-method blueprint trained by someone else for 6-max 100 bb cash. It runs on this machine
behind `sharingan-serve` (blueprint only, no search). Measurement only: no agent changes.

Lineups (same seed and blocks, so the same cards in every seat rotation):
  hero   [HERO, S, S, S, S, S]    HERO's payout return in slot 0 (1.0 = break even, no rake)
  ctrl   [S, S, S, S, S, S]       slot 0 is SHARINGAN itself: 1.0 in expectation by symmetry
Edge = hero slot 0 minus ctrl slot 0, block by block (duplicate: same cards, same seats, same opponents).

    .venv/bin/python -m research.external.sharingan_sng --seed 420 --blocks 200 --out results/external/sharingan
"""
from __future__ import annotations

import argparse
import json
import os

from poker.reference import provenance
from sng.runner import paired, run_sng, save


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=200)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--heroes", default="e1b_hu_sc,mathematical")
    ap.add_argument("--config", default="standard")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not 420 <= a.seed <= 439:
        raise SystemExit("this thread uses dev seeds 420-439 only")
    os.makedirs(a.out, exist_ok=True)
    S = f"sharingan:{a.port}"
    runs = {"ctrl": [S] * 6}
    for h in a.heroes.split(","):
        runs[h] = [h] + [S] * 5
    res = {}
    for name, lineup in runs.items():
        print(name, lineup, flush=True)
        r = run_sng(lineup, a.seed, a.blocks, a.config, workers=a.workers, progress=True)
        save(r, os.path.join(a.out, f"sng_{a.config}_{a.seed}_{name}.json"))
        res[name] = r
        print(f"  slot0 payout {r['agents'][0]['payout_return']:.3f} {r['agents'][0]['payout_return_ci95']}",
              flush=True)
    summary = {"seed": a.seed, "blocks": a.blocks, "config": a.config,
               "provenance": {h: provenance(h) for h in runs if h != "ctrl"}, "results": {}}
    for name in runs:
        if name == "ctrl":
            continue
        ag = res[name]["agents"][0]
        summary["results"][name] = {
            "payout_return": ag["payout_return"], "ci95": ag["payout_return_ci95"],
            "paired_vs_sharingan_seat": paired(res[name], res["ctrl"]),
            "bb_per_100": ag["bb_per_100"], "allin_adj_bb_per_100": ag["allin_adj_bb_per_100"],
            "finish_dist": ag["finish_dist"], "by_stage": ag["by_stage"]}
    json.dump(summary, open(os.path.join(a.out, f"sng_{a.config}_{a.seed}_summary.json"), "w"), indent=1)
    print(json.dumps({k: {"payout": round(v["payout_return"], 3),
                          "edge": v["paired_vs_sharingan_seat"]["payout_return"]} for k, v in
                      summary["results"].items()}, indent=1))


if __name__ == "__main__":
    main()
