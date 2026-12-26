"""Shared helpers: exact equity against known holdings, cluster bootstrap, buckets."""
from __future__ import annotations

import itertools
import random

from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev

BOARD_N = {0: 0, 1: 3, 2: 4, 3: 5}


def true_equity(holes: list, board: list, me: int, samples: int, rng: random.Random) -> float:
    """Pot share of holes[me] against the other KNOWN holdings from this board on: exact enumeration of the
    remaining board cards when 0-2 are missing, otherwise `samples` Monte Carlo runouts."""
    dead = set(board) | {c for h in holes for c in h}
    rest = [ID[c] for c in DECK if c not in dead]
    b = [ID[c] for c in board]
    hs = [[ID[c] for c in h] for h in holes]
    need = 5 - len(board)
    if need <= 2:
        runs = itertools.combinations(rest, need)
    else:
        runs = (rng.sample(rest, need) for _ in range(samples))
    tot = n = 0.0
    for r in runs:
        full = b + list(r)
        sc = [ev(full + h) for h in hs]
        best = min(sc)
        if sc[me] == best:
            tot += 1.0 / sc.count(best)
        n += 1
    return tot / n


def boot_ci(clusters: dict, stat, reps: int = 1000, seed: int = 7) -> list:
    """95% percentile interval of stat(list of rows) resampling clusters (tournament blocks) with replacement."""
    keys = list(clusters)
    if len(keys) < 2:
        return [None, None]
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        rows = []
        for _k in keys:
            rows.extend(clusters[keys[rng.randrange(len(keys))]])
        v = stat(rows)
        if v is not None:
            vals.append(v)
    if not vals:
        return [None, None]
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 4), round(vals[int(0.975 * len(vals)) - 1], 4)]


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def price_bucket(p: float) -> str:
    return "<0.20" if p < 0.2 else "0.20-0.30" if p < 0.3 else "0.30-0.40" if p < 0.4 else ">=0.40"


def opp_bucket(n_opp: int) -> str:
    return "1" if n_opp == 1 else "2" if n_opp == 2 else "3+"


def r4(x):
    return None if x is None else round(float(x), 4)
