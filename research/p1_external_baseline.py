"""P1.1: frozen subjects vs SHARINGAN B-local on confirmation seeds (experiments/p1_external_baseline_prereg.md)."""
import json
import sys
import time

sys.path.insert(0, ".")
from experience.seeds import CONFIRM_SEEDS_USED  # noqa: E402
from research.compare_challengers import holm_losses, pooled  # noqa: E402
from tournaments.runner import paired_diff, run_match  # noqa: E402

P = 8090
REF = f"sharingan:{P}"
SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz",
            "router": f"fallback:{P},router,results/fallback_router.json"}
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
    "5xSHARINGAN": [REF] * 5,
}
SEEDS = [487, 488, 489]
DECKS = 1000


def verdict(rows_by_table):
    per = {t: pooled(v) for t, v in rows_by_table.items()}
    m, se = pooled([r for v in rows_by_table.values() for r in v])
    lo, hi = m - 1.96 * se, m + 1.96 * se
    losses = holm_losses(per)
    wins = holm_losses({t: (-x, s) for t, (x, s) in per.items()})
    v = ("stronger than SHARINGAN B-local" if lo > 0 and not losses else
         "weaker than SHARINGAN B-local" if hi < 0 and not wins else "no established difference")
    return {"pooled": [m, lo, hi], "per_table": {t: [x, x - 1.96 * s, x + 1.96 * s] for t, (x, s) in per.items()},
            "holm_tables_subject_loses": losses, "holm_tables_subject_wins": wins, "verdict": v}


def main(out_path):
    for s in SEEDS:
        assert s in CONFIRM_SEEDS_USED, "seed must be registered first"
    # reproducibility: 1 vs 4 workers
    a1 = run_match(["mathematical"] + TABLES["5xSHARINGAN"], 50, 487, workers=1, chunk=10)
    a4 = run_match(["mathematical"] + TABLES["5xSHARINGAN"], 50, 487, workers=4, chunk=10)
    repro = a1["agents"][0]["bb_per_100"] == a4["agents"][0]["bb_per_100"] and \
        a1["agents"][0]["allin_adj_bb_per_100"] == a4["agents"][0]["allin_adj_bb_per_100"]
    print("reproducible 1 vs 4 workers:", repro, flush=True)
    res = {"prereg": "experiments/p1_external_baseline_prereg.md", "reference": REF, "seeds": SEEDS,
           "decks": DECKS, "reproducible_1_vs_4_workers": repro, "subjects": {}}
    rows = {k: {} for k in SUBJECTS}
    for t, opps in TABLES.items():
        for s in SEEDS:
            t0 = time.time()
            ref = run_match([REF] + opps, DECKS, s, workers=4, chunk=50)
            for name, spec in SUBJECTS.items():
                sub = run_match([spec] + opps, DECKS, s, workers=4, chunk=50)
                d = paired_diff(sub, ref)
                rows[name].setdefault(t, []).append({"seed": s, **d})
                print(f"{t:12s} {s} {name:8s} {d['diff_bb_per_100']:+8.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]"
                      f" ({time.time() - t0:.0f}s)", flush=True)
            res["subjects"] = {k: {"runs": v} for k, v in rows.items()}
            json.dump(res, open(out_path, "w"), indent=1)
    for k, v in rows.items():
        res["subjects"][k]["summary"] = verdict(v)
        print(k, json.dumps(res["subjects"][k]["summary"]), flush=True)
    json.dump(res, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
