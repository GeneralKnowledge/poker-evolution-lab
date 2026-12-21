"""T1 sample: thought records for E1-A and PPO s48 on dev seed 436 (EXPLORATORY; no tuning, no promotion).

    python research/thought_sample.py [decks]

Writes results/thought/sample_<agent>_<table>.jsonl.gz (one record per decision) and results/thought/summary.json.
"""
import gzip
import json
import random
import sys
import time
from collections import Counter

sys.path.insert(0, ".")
from poker.environment.game import play_hand  # noqa: E402
from poker.thought.recorder import Thinking  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402
from tournaments.seating import rotations  # noqa: E402

SEED = 436
SUBJECTS = {"e1a": "mathematical", "ppo_s48": "neural:training/checkpoints/ppo_s48.npz"}
TABLES = {"soft": ["random", "station", "tight", "aggressive", "balanced"],
          "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"]}


def run(spec, table, decks, record):
    recs = []
    subj = make(spec, SEED * 10)
    tag = {}
    wrapped = Thinking(subj, recs, hand_tag=lambda: dict(tag)) if record else subj
    agents = [wrapped] + [make(o, SEED * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    t = time.time()
    for k in range(decks):
        deck = deck_for(SEED, k)
        for r, rot in enumerate(rotations(6)):
            tag.update(seed=SEED, deck=k, rotation=r)
            for i, ag in enumerate(agents):
                ag.rng.seed(SEED * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(SEED + k * 6 + r))
    return recs, time.time() - t


def main():
    decks = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    summary = {"seed": SEED, "decks": decks, "status": "EXPLORATORY (dev seed)", "runs": {}}
    for name, spec in SUBJECTS.items():
        for table in TABLES:
            _, t_plain = run(spec, table, decks, False)
            recs, t_rec = run(spec, table, decks, True)
            path = f"results/thought/sample_{name}_{table}.jsonl.gz"
            with gzip.open(path, "wt") as f:
                for r in recs:
                    f.write(json.dumps(r, separators=(",", ":")) + "\n")
            raw = sum(len(json.dumps(r, separators=(",", ":"))) for r in recs)
            acts = Counter(r["decision"]["action"] for r in recs)
            last = {}  # one check per (hand, opponent): the agent's last range estimate in that hand
            for r in recs:
                for h in r["review"].get("hindsight_range_check", []):
                    last[(r["hand"]["no"], h["opponent"])] = h
            checks = list(last.values())
            exp = [r["review"]["expectation_check"] for r in recs if "expectation_check" in r["review"]]
            with_est = [e for e in exp if e["expected_fold_probability"] is not None and e["opponents_responding"]]
            summary["runs"][f"{name}/{table}"] = {
                "decisions": len(recs), "hands": decks * 6, "actions": dict(acts),
                "seconds_plain": round(t_plain, 1), "seconds_recording": round(t_rec, 1),
                "bytes_per_decision_json": round(raw / max(1, len(recs))),
                "shown_hands_checked_against_range": len(checks),
                "shown_hands_inside_estimated_preflop_range": sum(c["inside_estimated_range"] for c in checks),
                "bets_with_fold_estimate": len(with_est),
                "mean_expected_fold": round(sum(e["expected_fold_probability"] for e in with_est)
                                            / max(1, len(with_est)), 3),
                "observed_all_folded": round(sum(e["all_folded"] for e in with_est) / max(1, len(with_est)), 3),
            }
            print(name, table, summary["runs"][f"{name}/{table}"], flush=True)
    json.dump(summary, open("results/thought/summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
