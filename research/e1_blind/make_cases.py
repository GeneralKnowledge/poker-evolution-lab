"""E1 blind diagnosis: record E1-A and PPO s48 on dev seeds 438/439 and write blinded cases (EXPLORATORY).

    python research/e1_blind/make_cases.py      # -> results/e1_blind/cases_S{1,2,3}.jsonl, key.json
"""
import json
import os
import random
import sys

sys.path.insert(0, ".")
from poker.environment.game import play_hand  # noqa: E402
from poker.thought.recorder import Thinking  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402
from tournaments.seating import rotations  # noqa: E402

SEEDS = (438, 439)
DECKS = 40
PER_TABLE = 30
SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz"}
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
OUT = "results/e1_blind"


def record(spec, table, seed):
    recs = []
    agents = [Thinking(make(spec, seed * 10), recs)] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
    return recs


def eligible(r):
    o, a = r["observation"], r["decision"]["action"]
    return o["to_call_bb"] > 0 or (o["street"] != "preflop" and a in ("bet", "raise", "all-in"))


def blind(r, table_id):
    """Everything up to the decision; nothing about who the agent is or what happened afterwards."""
    obs = {k: v for k, v in r["observation"].items() if k not in ("seat",)}
    interp = dict(r["interpretation"])
    interp["opponents"] = [{k: v for k, v in o.items() if k not in ("name", "seat")} for o in interp.get("opponents", [])]
    dec = {k: v for k, v in r["decision"].items() if k in ("action", "amount_bb", "reason", "rule_fired",
                                                           "policy_action")}
    ann = {k: v for k, v in r["annotations"].items() if k not in ("sensitivity", "sensitivity_note")}
    return {"table": table_id, "observation": obs, "interpretation": interp, "evaluation": r["evaluation"],
            "decision": dec, "annotations": ann}


def main():
    os.makedirs(OUT, exist_ok=True)
    rng = random.Random(438)
    labels = ["Agent X", "Agent Y"]
    rng.shuffle(labels)
    agent_label = dict(zip(SUBJECTS, labels))
    tids = ["T1", "T2", "T3", "T4"]
    rng.shuffle(tids)
    table_label = dict(zip(TABLES, tids))
    pools = {}
    for name, spec in SUBJECTS.items():
        for table in TABLES:
            rs = [r for seed in SEEDS for r in record(spec, table, seed) if eligible(r)]
            pools[(name, table)] = rs
            print(name, table, len(rs), flush=True)
    samples = {1: [], 2: [], 3: []}
    for (name, table), rs in pools.items():
        key = sorted(pools).index((name, table))
        idx = list(range(len(rs)))
        random.Random(4380 + key).shuffle(idx)
        assert len(idx) >= 3 * PER_TABLE, (name, table, len(idx))
        for s in (1, 2, 3):
            for i in idx[(s - 1) * PER_TABLE: s * PER_TABLE]:
                samples[s].append({"agent": agent_label[name], **blind(rs[i], table_label[table])})
    for s, cases in samples.items():
        with open(f"{OUT}/cases_S{s}.jsonl", "w") as f:
            for c in cases:
                f.write(json.dumps(c, separators=(",", ":")) + "\n")
    json.dump({"agents": agent_label, "tables": table_label, "seeds": SEEDS, "decks": DECKS,
               "pool_sizes": {f"{a}/{t}": len(v) for (a, t), v in pools.items()}},
              open(f"{OUT}/key.json", "w"), indent=1)


if __name__ == "__main__":
    main()
