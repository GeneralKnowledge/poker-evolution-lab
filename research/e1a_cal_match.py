"""Paired match: E1-A with the calibration layer vs frozen E1-A, same decks and seats (EXPLORATORY, dev seeds 440-441).

    python research/e1a_cal_match.py results/e1a_cal_match.json
"""
import json
import math
import sys

sys.path.insert(0, ".")
from tournaments.runner import paired_diff, run_match  # noqa: E402

TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
SEEDS = (440, 441)
DECKS = 1000


def main(out):
    res = {}
    for t, opps in TABLES.items():
        for s in SEEDS:
            a = run_match(["mathematical_cal"] + opps, DECKS, s, workers=4, chunk=50)
            b = run_match(["mathematical"] + opps, DECKS, s, workers=4, chunk=50)
            d = paired_diff(a, b)
            res.setdefault(t, []).append({"seed": s, **d})
            print(t, s, f"{d['diff_bb_per_100']:+.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]", flush=True)
    per = {}
    for t, rows in res.items():
        m = sum(r["diff_bb_per_100"] for r in rows) / len(rows)
        se = math.sqrt(sum(((r["ci95"][1] - r["ci95"][0]) / 3.92) ** 2 for r in rows)) / len(rows)
        per[t] = {"mean": m, "ci95": [m - 1.96 * se, m + 1.96 * se]}
    m = sum(v["mean"] for v in per.values()) / len(per)
    se = math.sqrt(sum(((v["ci95"][1] - v["ci95"][0]) / 3.92) ** 2 for v in per.values())) / len(per)
    json.dump({"status": "EXPLORATORY: dev seeds 440-441", "decks": DECKS, "rows": res, "per_table": per,
               "pooled": {"mean": m, "ci95": [m - 1.96 * se, m + 1.96 * se]}}, open(out, "w"), indent=1)
    print("pooled", round(m, 1), [round(m - 1.96 * se, 1), round(m + 1.96 * se, 1)], per)


if __name__ == "__main__":
    main(sys.argv[1])
