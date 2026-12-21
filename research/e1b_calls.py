"""E1-B post-flop calling diagnostic: E1-B arms vs frozen E1-A, paired per table (same decks, seats).

Usage: python research/e1b_calls.py --seeds S.. --decks N --arms SPEC.. --out results/X.json
Tables = the disagreement-analysis tables; 'competent' = styles + 5xE1-A, 'weak' = soft + adversarial + mixed.
"""
import argparse
import json
import math
import sys

sys.path.insert(0, ".")
from research.disagree import TABLES  # noqa: E402
from tournaments.runner import paired_diff, run_match  # noqa: E402

GROUPS = {"competent": ["styles", "5xE1-A"], "weak": ["soft", "adversarial", "mixed"]}


def pool(cells):
    m = sum(c["mean"] for c in cells) / len(cells)
    se = math.sqrt(sum(c["se"] ** 2 for c in cells)) / len(cells)
    return {"mean": m, "se": se, "ci95": [m - 1.96 * se, m + 1.96 * se]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--decks", type=int, default=400)
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from experience.seeds import purpose_of_seed
    for s in a.seeds:
        assert purpose_of_seed(s) in ("monitor", "confirm"), s
    cells = {arm: {} for arm in a.arms}
    stats = {}
    for t, opps in TABLES.items():
        for s in a.seeds:
            base = run_match(["mathematical"] + opps, a.decks, s, workers=4, chunk=50)
            stats.setdefault("E1-A", {}).setdefault(t, []).append(base["agents"][0]["fold_to_bet"])
            for arm in a.arms:
                m = run_match([arm] + opps, a.decks, s, workers=4, chunk=50)
                d = paired_diff(m, base)
                c = {"seed": s, "mean": d["diff_bb_per_100"], "se": (d["ci95"][1] - d["ci95"][0]) / 3.92}
                cells[arm].setdefault(t, []).append(c)
                stats.setdefault(arm, {}).setdefault(t, []).append(m["agents"][0]["fold_to_bet"])
                print(f"{arm:18s} {t:12s} s{s} {c['mean']:+7.1f} +/- {1.96 * c['se']:.1f}", flush=True)
    summary = {}
    for arm, per in cells.items():
        tabs = {t: pool(v) for t, v in per.items()}
        summary[arm] = {"per_table": tabs, **{g: pool([tabs[t] for t in ts]) for g, ts in GROUPS.items()},
                        "all": pool(list(tabs.values()))}
        s = summary[arm]
        print(f"{arm:18s} competent {s['competent']['mean']:+.1f} [{s['competent']['ci95'][0]:+.1f},{s['competent']['ci95'][1]:+.1f}]"
              f"  weak {s['weak']['mean']:+.1f} [{s['weak']['ci95'][0]:+.1f},{s['weak']['ci95'][1]:+.1f}]", flush=True)
    json.dump({"seeds": a.seeds, "decks": a.decks, "cells": cells, "summary": summary, "fold_to_bet": stats},
              open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
