"""Run the decision sanity checker over every decision of each subject (EXPLORATORY, dev seeds 432/433).

    python research/sanity_run.py results/sanity_run.json
"""
import json
import multiprocessing as mp
import os
import random
import sys
from collections import Counter

sys.path.insert(0, ".")
SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz",
            "router": "fallback:8090,router,results/fallback_router.json"}
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}

SEEDS = (432, 433)
DECKS = int(os.environ.get("SR_DECKS", 500))


class Checked:
    def __init__(self, inner):
        self.inner, self.issues, self.decisions, self.examples = inner, Counter(), 0, {}

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def act(self, obs):
        from poker.evaluation.sanity import check
        a = self.inner.act(obs)
        self.decisions += 1
        for i in check(obs, a, dict(getattr(self.inner, "last", {}) or {})):
            self.issues[f"{i.check}/{i.severity}"] += 1
            self.examples.setdefault(f"{i.check}/{i.severity}", i.detail)
        return a


def _chunk(args):
    from poker.environment.game import play_hand
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    subject, table, seed = args
    subj = Checked(make(SUBJECTS[subject], seed * 10))
    agents = [subj] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
    return {"subject": subject, "table": table, "seed": seed, "decisions": subj.decisions,
            "issues": dict(subj.issues), "examples": subj.examples}


def main(out):
    jobs = [(s, t, seed) for s in SUBJECTS for t in TABLES for seed in SEEDS]
    with mp.get_context("fork").Pool(4) as pool:
        rows = list(pool.imap_unordered(_chunk, jobs))
    summary = {}
    for s in SUBJECTS:
        rs = [r for r in rows if r["subject"] == s]
        n = sum(r["decisions"] for r in rs)
        c = Counter()
        for r in rs:
            c.update(r["issues"])
        summary[s] = {"decisions": n, "per_1000_decisions": {k: 1000 * v / n for k, v in c.most_common()},
                      "by_table": {t: {k: 1000 * v / sum(r["decisions"] for r in rs if r["table"] == t)
                                       for k, v in sum((Counter(r["issues"]) for r in rs if r["table"] == t),
                                                       Counter()).items()} for t in TABLES}}
        print(s, n, {k: round(v, 2) for k, v in summary[s]["per_1000_decisions"].items()}, flush=True)
    json.dump({"status": "EXPLORATORY: dev seeds", "seeds": SEEDS, "decks": DECKS, "summary": summary, "rows": rows},
              open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
