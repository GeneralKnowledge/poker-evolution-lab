"""Frozen L1.1 alone at a 6-max 100 bb cash table with five copies of SHARINGAN-1 (SHARINGAN's home format).

Same design as sharingan_sng.py: hero lineup [HERO, S x5] and control [S x6] on the same seed (same decks, every
deck played in all six seat rotations); edge = hero slot 0 minus SHARINGAN in slot 0, deck by deck, all-in
adjusted. Agents keep their opponent models within a session of `chunk` decks. Measurement only.

    .venv/bin/python -m research.external.sharingan_cash --seed 421 --decks 3000 --out results/external/sharingan
"""
from __future__ import annotations

import argparse
import json
import os

from poker.reference import provenance
from tournaments.runner import paired_diff, run_match, save


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--decks", type=int, default=3000)
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--heroes", default="e1b_hu_sc,mathematical")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not 420 <= a.seed <= 439:
        raise SystemExit("this thread uses dev seeds 420-439 only")
    os.makedirs(a.out, exist_ok=True)
    S = f"sharingan:{a.port}"
    runs = {"ctrl": [S] * 6, **{h: [h] + [S] * 5 for h in a.heroes.split(",")}}
    res = {}
    for name, lineup in runs.items():
        print(name, flush=True)
        r = run_match(lineup, a.decks, a.seed, workers=a.workers, progress=True)
        save(r, os.path.join(a.out, f"cash_{a.seed}_{name}.json"))
        res[name] = r
        ag = r["agents"][0]
        print(f"  slot0 {ag['allin_adj_bb_per_100']:+.1f} bb/100 adj {ag['allin_adj_ci95']}", flush=True)
    summary = {"seed": a.seed, "decks": a.decks, "hands_per_lineup": a.decks * 6,
               "provenance": {h: provenance(h) for h in runs if h != "ctrl"}, "results": {}}
    for name in runs:
        if name != "ctrl":
            ag = res[name]["agents"][0]
            summary["results"][name] = {"bb_per_100": ag["bb_per_100"], "ci95": ag["ci95"],
                                        "allin_adj_bb_per_100": ag["allin_adj_bb_per_100"],
                                        "allin_adj_ci95": ag["allin_adj_ci95"],
                                        "edge_vs_sharingan_seat": paired_diff(res[name], res["ctrl"])}
    json.dump(summary, open(os.path.join(a.out, f"cash_{a.seed}_summary.json"), "w"), indent=1)
    print(json.dumps(summary["results"], indent=1))


if __name__ == "__main__":
    main()
