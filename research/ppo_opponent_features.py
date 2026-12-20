"""How fast do PPO s48's opponent features separate weak tables from competent ones? (EXPLORATORY, dev seeds 442/443)

PPO s48 sees opponents only through its feature builder's statistics (VPIP, PFR, aggression, fold-to-bet,
confidence). The counterfactual replay showed the policy reacts correctly to those features, so its
opponent-dependent bluffing depends on whether the features actually tell the tables apart, and how quickly.

For every PPO decision we record the opponent features and the number of hands played so far. A logistic
classifier (weak = soft/adversarial vs competent = styles/5xE1-A) is fitted on seed 442 per hands-seen bin and
tested on seed 443 (AUC). Feature means per table and bin show what the policy actually sees.

    python research/ppo_opponent_features.py results/ppo_opponent_features.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import statistics
import sys

import numpy as np

sys.path.insert(0, ".")

TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "5xE1-A": ["mathematical"] * 5,
}
WEAK = {"soft", "adversarial"}
FEATS = ["opp_vpip_mean", "opp_pfr_mean", "opp_agg_mean", "opp_fold_to_bet_min", "opp_fold_to_bet_mean",
         "opp_confidence_mean"]
BINS = [(0, 20), (20, 50), (50, 100), (100, 200), (200, 500), (500, 10 ** 9)]
DECKS = int(os.environ.get("PF_DECKS", 150))


def _run(args):
    from poker.environment.game import play_hand
    from poker.representation.features import NAMES
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    table, seed = args
    ppo = make("neural:training/checkpoints/ppo_s48.npz", seed * 10)
    rows = []
    hand = [0]
    orig = ppo.act

    def act(obs):
        a = orig(obs)
        x = ppo.last_x
        rows.append((hand[0], [float(x[NAMES.index(f)]) for f in FEATS]))
        return a
    ppo.act = act
    agents = [ppo] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
            hand[0] += 1
    return table, seed, rows


def _auc(scores, labels):
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    order = sorted((s, y) for s, y in zip(scores, labels))
    rank_sum, i = 0.0, 0
    while i < len(order):
        j = i
        while j < len(order) and order[j][0] == order[i][0]:
            j += 1
        r = (i + j + 1) / 2
        rank_sum += r * sum(1 for k in range(i, j) if order[k][1])
        i = j
    return (rank_sum - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def _logit_fit(X, y, iters=400, lr=0.5):
    X = np.asarray(X)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    Z = (X - mu) / sd
    w, b = np.zeros(Z.shape[1]), 0.0
    yv = np.asarray(y, dtype=float)
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        g = p - yv
        w -= lr * (Z.T @ g / len(yv) + 1e-3 * w)
        b -= lr * g.mean()
    return lambda Xn: (((np.asarray(Xn) - mu) / sd) @ w + b)


def main(out):
    jobs = [(t, s) for t in TABLES for s in (442, 443)]
    with mp.get_context("fork").Pool(4) as pool:
        res = list(pool.imap_unordered(_run, jobs))
    data = {(t, s): rows for t, s, rows in res}
    report = {"bins": {}, "means": {}}
    for lo, hi in BINS:
        name = f"{lo}-{hi if hi < 10 ** 9 else 'inf'}"
        sel = lambda t, s: [f for h, f in data[(t, s)] if lo <= h < hi]
        Xtr, ytr, Xte, yte = [], [], [], []
        for t in TABLES:
            a, b = sel(t, 442), sel(t, 443)
            Xtr += a
            ytr += [t in WEAK] * len(a)
            Xte += b
            yte += [t in WEAK] * len(b)
            report["means"].setdefault(t, {})[name] = {f: statistics.fmean(v[i] for v in a + b) if a + b else None
                                                       for i, f in enumerate(FEATS)}
        if Xtr and Xte:
            f = _logit_fit(Xtr, ytr)
            auc = _auc(list(f(Xte)), yte)
            # also: competent vs competent and weak vs weak are not needed; per-feature AUC for insight
            per = {FEATS[i]: _auc([x[i] for x in Xte], yte) for i in range(len(FEATS))}
            report["bins"][name] = {"decisions_test": len(Xte), "auc_weak_vs_competent": auc, "per_feature_auc": per}
        print(name, report["bins"].get(name, {}).get("auc_weak_vs_competent"), flush=True)
    json.dump({"status": "EXPLORATORY: dev seeds 442 (fit) / 443 (test)", "decks": DECKS, "report": report},
              open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
