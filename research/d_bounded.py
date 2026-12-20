"""Experiment D: bounded exploitation on the robust router base. EXPLORATORY gate fit on monitor seeds 4300/4301;
evaluation pre-registered in experiments/d_bounded_prereg.md.

The gate decides from s48's own opponent features (public statistics only) whether the field is one s48 beats
(exploit) or one it does not (stay on the router). Labels are fixed by evidence gathered before D:
  exploit (1): soft, styles, adversarial, 5xE1-A, mixed  (s48 beat the router on all 10 cells, 5cc50c9)
  stay    (0): 5x router (s48 +12 n.s., ABR3), 5x SHARINGAN (wins that table vs all, P1),
               5x ABR3 s48-exploiter (+367 vs s48)

    python research/d_bounded.py fitgate
"""
from __future__ import annotations

import json
import multiprocessing as mp
import random
import sys

import numpy as np

sys.path.insert(0, ".")
from poker.agents.bounded import FEATS  # noqa: E402

P = 8090
ROUTER = f"fallback:{P},router,results/fallback_router.json"
EXPLOITER = "results/d_s48_exploiter.npz"  # copy of the ABR3 exploiter trained against s48 (seed base 145000000)
FIELDS = {
    "soft": (1, ["random", "station", "tight", "aggressive", "balanced"]),
    "styles": (1, ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"]),
    "adversarial": (1, ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"]),
    "5xE1-A": (1, ["mathematical"] * 5),
    "mixed": (1, ["station", "aggressive", f"sharingan:{P}", "mathematical", "style:bluffer"]),
    "5xrouter": (0, [ROUTER] * 5),
    "5xSHARINGAN": (0, [f"sharingan:{P}"] * 5),
    "5xs48-exploiter": (0, [f"neural:{EXPLOITER}"] * 5),
}
MIN_HANDS, P_MIN = 50, 0.9
DECKS = 60


def _run(args):
    from poker.environment.game import play_hand
    from poker.representation.features import NAMES
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    table, seed = args
    lab, opps = FIELDS[table]
    s48 = make("neural:training/checkpoints/ppo_s48.npz", seed * 10)
    idx = [NAMES.index(f) for f in FEATS]
    rows, hand = [], [0]
    orig = s48.act

    def act(obs):
        a = orig(obs)
        if hand[0] >= MIN_HANDS:
            rows.append([float(s48.last_x[i]) for i in idx])
        return a
    s48.act = act
    agents = [s48] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(opps)]
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
            hand[0] += 1
    return table, lab, rows


def collect(seed):
    with mp.get_context("fork").Pool(4) as pool:
        out = pool.map(_run, [(t, seed) for t in FIELDS])
    X = np.array([r for _, _, rows in out for r in rows])
    y = np.array([lab for _, lab, rows in out for _ in rows])
    t = [tb for tb, _, rows in out for _ in rows]
    return X, y, t


def _logit(X, y, iters=3000, lr=0.5, l2=1e-3):
    w, b = np.zeros(X.shape[1]), 0.0
    sw = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))  # balance the two classes
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ w + b)))
        g = (p - y) * sw
        w -= lr * (X.T @ g / len(y) + l2 * w)
        b -= lr * g.mean()
    return w, b


def fitgate():
    Xf, yf, tf = collect(4300)
    Xc, yc, tc = collect(4301)
    mu, sd = Xf.mean(0), Xf.std(0) + 1e-9
    w, b = _logit((Xf - mu) / sd, yf)
    rep = {}
    for name, X, y, t in (("fit_4300", Xf, yf, tf), ("check_4301", Xc, yc, tc)):
        p = 1 / (1 + np.exp(-(((X - mu) / sd) @ w + b)))
        rep[name] = {tb: {"label": FIELDS[tb][0], "share_exploit": float(np.mean(p[np.array(t) == tb] >= P_MIN))}
                     for tb in FIELDS}
    g = {"status": "EXPLORATORY gate, monitor seeds 4300 fit / 4301 check, s48 decisions after 50 hands",
         "features": FEATS, "w": w.tolist(), "b": b, "mu": mu.tolist(), "sd": sd.tolist(), "p_min": P_MIN,
         "min_hands": MIN_HANDS, "share_of_decisions_in_exploit_mode": rep}
    json.dump(g, open("results/d_gate.json", "w"), indent=1)
    for k, v in rep.items():
        print(k, {tb: (x["label"], round(x["share_exploit"], 3)) for tb, x in v.items()})


if __name__ == "__main__":
    fitgate()
