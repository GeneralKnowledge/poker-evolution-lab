"""R1: a candidate vs a baseline on the held-out benchmark tables, paired on the same deals.

Pre-registered in experiments/r1_robustness_prereg.md; seeds must already be recorded in
experience/seeds.py HELDOUT_SEEDS_USED.

    python research/r1_heldout.py neural:A.npz neural:training/checkpoints/ppo_s48.npz 510 out.json
"""
import json
import sys

sys.path.insert(0, ".")
from benchmark.heldout import TABLES  # noqa: E402
from experience.seeds import HELDOUT_SEEDS_USED  # noqa: E402
from tournaments.runner import paired_diff, run_match  # noqa: E402

spec, base, seed, out_path = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
decks = int(sys.argv[5]) if len(sys.argv) > 5 else 1500
assert seed in HELDOUT_SEEDS_USED, "record the held-out seed first"
out = {"subject": spec, "baseline": base, "seed": seed, "decks": decks}
for t, opps in TABLES.items():
    lo = [o if o == "aggressive" else f"heldout:{o}" for o in opps]
    a = run_match([spec] + lo, decks, seed, workers=4, allow_heldout=True)
    b = run_match([base] + lo, decks, seed, workers=4, allow_heldout=True)
    out[t] = paired_diff(a, b)
    keep = ("vpip", "pfr", "fold_freq", "fold_to_bet", "wtsd", "allin_hands", "action_mix", "action_entropy_bits")
    out[t]["style"] = {"subject": {k: a["agents"][0][k] for k in keep}, "baseline": {k: b["agents"][0][k] for k in keep}}
    print(t, out[t], flush=True)
json.dump(out, open(out_path, "w"), indent=1)
