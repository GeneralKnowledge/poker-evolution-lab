"""Experiment D strength comparison (pre-registered, experiments/d_bounded_prereg.md): confirm seeds 457/458."""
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
ARMS = {"bounded": f"bounded:{P}", "router": f"fallback:{P},router,results/fallback_router.json",
        "s48": "neural:training/checkpoints/ppo_s48.npz"}
SEEDS, DECKS = (457, 458), 500


def main(out):
    res = {}
    for t, opps in TABLES.items():
        for s in SEEDS:
            m = {a: run_match([spec] + opps, DECKS, s, workers=4, chunk=25) for a, spec in ARMS.items()}
            for b in ("router", "s48"):
                d = paired_diff(m["bounded"], m[b])
                res.setdefault(f"bounded-{b}", {}).setdefault(t, []).append({"seed": s, **d})
                print(f"bounded-{b}", t, s, f"{d['diff_bb_per_100']:+.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]", flush=True)
    summary = {}
    for name, per in res.items():
        tabs = {}
        for t, rows in per.items():
            mm = sum(r["diff_bb_per_100"] for r in rows) / len(rows)
            se = math.sqrt(sum(((r["ci95"][1] - r["ci95"][0]) / 3.92) ** 2 for r in rows)) / len(rows)
            tabs[t] = {"mean": mm, "se": se, "ci95": [mm - 1.96 * se, mm + 1.96 * se]}
        mm = sum(v["mean"] for v in tabs.values()) / len(tabs)
        se = math.sqrt(sum(v["se"] ** 2 for v in tabs.values())) / len(tabs)
        summary[name] = {"per_table": tabs, "pooled": {"mean": mm, "ci95": [mm - 1.96 * se, mm + 1.96 * se]}}
        print(name, "pooled", round(mm, 1), [round(mm - 1.96 * se, 1), round(mm + 1.96 * se, 1)], flush=True)
    json.dump({"status": "pre-registered, confirm seeds 457/458", "rows": res, "summary": summary}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
