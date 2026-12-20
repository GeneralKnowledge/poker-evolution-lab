"""Experiment C (= spec D1): adaptive computation at equal measured CPU time. EXPLORATORY, monitor seeds.

  timing  <seed> <decks> <spec...>   CPU time per decision, samples, thinking share for each subject spec,
                                     played in seat rotation at the four tables (single process per table)
  calib                              pick n1 for adaptive (n0 = 50, delta = 2.0 fixed in advance) so its mean CPU
                                     per decision matches `full` on calibration seed 4200
  match   <out>                      paired bb/100 on seeds 4201/4202: adaptive vs full (core test), and the ladder
                                     lite -> stats -> full
"""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import random
import sys
import zlib

sys.path.insert(0, ".")

TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
CALIB_SEED, MATCH_SEEDS = 4200, (4201, 4202)
N0, DELTA = 50, 2.0


def _timing(args):
    from poker.environment.game import play_hand
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    spec, table, seed, decks = args
    subj = make(spec, seed * 10)
    agents = [subj] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(decks):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
    return spec, table, dict(subj.stats)


def timing(seed, decks, specs, workers=4):
    jobs = [(s, t, seed, decks) for s in specs for t in TABLES]
    out = {}
    with mp.get_context("fork").Pool(workers) as pool:
        for spec, table, st in pool.imap_unordered(_timing, jobs):
            out.setdefault(spec, {})[table] = st
    rep = {}
    for spec, per in out.items():
        tot = {k: sum(p[k] for p in per.values()) for k in next(iter(per.values()))}
        rep[spec] = {"cpu_ms_per_decision": 1000 * tot["cpu_s"] / tot["decisions"],
                     "samples_per_decision": tot["samples"] / tot["decisions"],
                     "thinking_share_of_equity_calls": tot["thinking"] / max(1, tot["equity_calls"]),
                     "per_table_cpu_ms": {t: 1000 * p["cpu_s"] / p["decisions"] for t, p in per.items()},
                     "totals": tot}
        print(spec, {k: round(v, 3) for k, v in rep[spec].items() if not isinstance(v, dict)}, flush=True)
    return rep


def calib(decks=150):
    specs = ["thinking:full"] + [f"thinking:adaptive,n0={N0},n1={n1},delta={DELTA}" for n1 in (200, 300, 400, 600, 800)]
    rep = timing(CALIB_SEED, decks, specs)
    full = rep["thinking:full"]["cpu_ms_per_decision"]
    best = min(specs[1:], key=lambda s: abs(rep[s]["cpu_ms_per_decision"] - full))
    json.dump({"status": "EXPLORATORY calibration, monitor seed 4200", "rule": "n0=50, delta=2.0 fixed; n1 chosen so "
               "adaptive mean CPU per decision is closest to full", "chosen": best, "timing": rep},
              open("results/c_calibration.json", "w"), indent=1)
    print("chosen", best)


def match(out, decks=1000):
    from tournaments.runner import paired_diff, run_match
    adaptive = json.load(open("results/c_calibration.json"))["chosen"]
    arms = {"lite": "thinking:lite", "stats": "thinking:stats", "full": "thinking:full", "adaptive": adaptive}
    comps = [("adaptive", "full"), ("stats", "lite"), ("full", "stats"), ("full", "lite")]
    res = {}
    for t, opps in TABLES.items():
        for s in MATCH_SEEDS:
            m = {a: run_match([spec] + opps, decks, s, workers=4, chunk=50) for a, spec in arms.items()}
            for a, b in comps:
                d = paired_diff(m[a], m[b])
                res.setdefault(f"{a}-{b}", {}).setdefault(t, []).append({"seed": s, **d})
                print(f"{a}-{b}", t, s, f"{d['diff_bb_per_100']:+.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]", flush=True)
    summary = {}
    for name, per in res.items():
        tabs = {}
        for t, rows in per.items():
            mm = sum(r["diff_bb_per_100"] for r in rows) / len(rows)
            se = math.sqrt(sum(((r["ci95"][1] - r["ci95"][0]) / 3.92) ** 2 for r in rows)) / len(rows)
            tabs[t] = {"mean": mm, "ci95": [mm - 1.96 * se, mm + 1.96 * se]}
        mm = sum(v["mean"] for v in tabs.values()) / len(tabs)
        se = math.sqrt(sum(((v["ci95"][1] - v["ci95"][0]) / 3.92) ** 2 for v in tabs.values())) / len(tabs)
        summary[name] = {"per_table": tabs, "pooled": {"mean": mm, "ci95": [mm - 1.96 * se, mm + 1.96 * se]}}
        print(name, "pooled", round(mm, 1), [round(mm - 1.96 * se, 1), round(mm + 1.96 * se, 1)], flush=True)
    tim = timing(MATCH_SEEDS[0], 200, list(arms.values()))
    json.dump({"status": "EXPLORATORY: monitor seeds 4201/4202", "arms": arms, "rows": res, "summary": summary,
               "timing_seed_4201": tim}, open(out, "w"), indent=1)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "timing":
        timing(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:])
    elif c == "calib":
        calib()
    else:
        match(sys.argv[2])
