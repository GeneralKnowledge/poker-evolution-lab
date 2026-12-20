"""R1 drift diagnosis (dev seeds only): R1-A / R1-C checkpoints vs PPO s48, paired, along training.

Exploratory. Held-out opponents and seeds are not used.

    python research/r1_diagnose.py /home/user/r1 results/r1_diagnose.json
"""
import json
import sys

sys.path.insert(0, ".")
from tournaments.runner import paired_diff, run_match  # noqa: E402

S48 = "neural:training/checkpoints/ppo_s48.npz"
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "aggro": ["aggressive", "style:aggressive", "style:bluffer", "baitswitch", "showbluffer"],
    "5xE1-A": ["mathematical"] * 5,
    "5xs48": [S48] * 5,
}
SEEDS = [420, 421]
DECKS = 400
KEEP = ("vpip", "pfr", "fold_to_bet", "wtsd", "allin_hands", "action_mix")

run_dir, out_path = sys.argv[1], sys.argv[2]
arms = sys.argv[3:] or ["A", "C"]
out = {"status": "EXPLORATORY: dev seeds 420/421, drift diagnosis", "seeds": SEEDS, "decks": DECKS, "tables": TABLES,
       "rows": []}
base_cache = {}
for arm in arms:
    for it in range(250, 2001, 250):
        spec = f"neural:{run_dir}/{arm}/it{it:05d}.npz"
        for t, opps in TABLES.items():
            for s in SEEDS:
                a = run_match([spec] + opps, DECKS, s, workers=4)
                if (t, s) not in base_cache:
                    base_cache[(t, s)] = run_match([S48] + opps, DECKS, s, workers=4)
                b = base_cache[(t, s)]
                d = paired_diff(a, b)
                row = {"arm": arm, "it": it, "table": t, "seed": s, **d,
                       "style": {k: a["agents"][0][k] for k in KEEP},
                       "base_style": {k: b["agents"][0][k] for k in KEEP}}
                out["rows"].append(row)
                print(arm, it, t, s, round(d["diff_bb_per_100"], 1), round(row["style"]["vpip"], 3), flush=True)
        json.dump(out, open(out_path, "w"), indent=1)
