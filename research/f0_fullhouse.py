"""F0: Fullhouse Bot v17 (shipped weights, their runtime unchanged) vs our agents. EXPLORATORY, monitor 4400/4401.

Paired: fullhouse - X for X in E1-A, PPO s48, router, on the five tables of the challenger comparison.
Fullhouse was trained for 400-hand stack-carrying matches; ours are 100 bb-reset cash hands.
"""
import json
import math
import sys

sys.path.insert(0, ".")
from tournaments.runner import paired_diff, run_match  # noqa: E402

P = 8090
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
    "mixed": ["station", "aggressive", f"sharingan:{P}", "mathematical", "style:bluffer"],
}
ARMS = {"fullhouse": "fullhouse", "E1-A": "mathematical", "s48": "neural:training/checkpoints/ppo_s48.npz",
        "router": f"fallback:{P},router,results/fallback_router.json"}
SEEDS, DECKS = (4400, 4401), 400


def main(out):
    res, stats = {}, {}
    for t, opps in TABLES.items():
        for s in SEEDS:
            m = {a: run_match([spec] + opps, DECKS, s, workers=4, chunk=50) for a, spec in ARMS.items()}
            stats.setdefault(t, []).append({k: m["fullhouse"]["agents"][0][k] for k in ("vpip", "pfr", "fold_to_bet", "wtsd")})
            for b in ("E1-A", "s48", "router"):
                d = paired_diff(m["fullhouse"], m[b])
                res.setdefault(f"fullhouse-{b}", {}).setdefault(t, []).append({"seed": s, **d})
                print(f"fullhouse-{b}", t, s, f"{d['diff_bb_per_100']:+.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]", flush=True)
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
    json.dump({"status": "EXPLORATORY: monitor seeds 4400/4401", "fullhouse_commit": "e504793", "rows": res,
               "summary": summary, "fullhouse_style": stats}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
