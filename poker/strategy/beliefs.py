"""Hand-level beliefs: one weight per hole pair (1,326), updated by P(action | hand).

The representation Slumbot2019 (`vcfr.cpp`, OppChoice) and Sharingan (`beliefs.rs`) use, with a generic likelihood
because we have no trusted strategy for our opponents. Same functions as the read-only study
`research/external/belief_x1x2.py` (arm A3 of `experiments/belief_ablation_result.md`), packaged for agents:

- prior: the top `width` share of combos by preflop strength, mixed with 5% uniform, card removal applied;
- strength: potential-aware made-hand percentile (the hand's percentile on the completed board, averaged over
  run-outs: every river on the turn, 40 seeded turn+river pairs on the flop);
- update on a response to a bet: P(continue | h) = sigmoid(k (strength - t)), t set so the belief-weighted mean
  equals the opponent's continue rate for that street and bet-size bucket; raise likewise; tremble eps.
Only responses to bets update the belief: a generic monotone likelihood for checks and leads failed against a
balanced opponent (dev, variant v2).
"""
from __future__ import annotations

import zlib

import numpy as np

from .cards import DECK
from .fasteval import ID, ev
from .ranges import combos_by_strength

HOLES = [(DECK[a], DECK[b]) for a in range(52) for b in range(a + 1, 52)]
HIDX = {h: i for i, h in enumerate(HOLES)}
HID = [(ID[a], ID[b]) for a, b in HOLES]
CARDMASK = {c: np.array([c in h for h in HOLES]) for c in DECK}
ORDER = np.array([HIDX[tuple(sorted(h, key=DECK.index))] for h in combos_by_strength()])
SIZE_EDGES = (0.4, 0.8, 1.2)
FLOOR, K, EPS = 0.05, 8.0, 0.05
BIG = 1 << 30


def hidx(h) -> int:
    return HIDX[tuple(sorted(h, key=DECK.index))]


def dead_mask(cards) -> np.ndarray:
    m = np.zeros(len(HOLES), bool)
    for c in cards:
        m |= CARDMASK[c]
    return m


_scores: dict = {}
_strength: dict = {}


def scores(board) -> np.ndarray:
    """phevaluator score of every hole pair on this board (lower = stronger); colliding pairs get BIG."""
    key = tuple(board)
    s = _scores.get(key)
    if s is None:
        b = [ID[c] for c in board]
        s = np.array([ev(b + [x, y]) for x, y in HID], dtype=np.int64)
        s[dead_mask(board)] = BIG
        if len(_scores) > 50000:
            _scores.clear()
        _scores[key] = s
    return s


def percentile(board) -> np.ndarray:
    s = scores(board)
    live = s < BIG
    srt = np.sort(s[live])
    right = np.searchsorted(srt, s, side="right")
    left = np.searchsorted(srt, s, side="left")
    q = (len(srt) - right + 0.5 * (right - left - 1)) / max(1, len(srt) - 1)
    q[~live] = 0.0
    return q


def strength(board) -> np.ndarray:
    if len(board) == 5:
        return percentile(board)
    key = tuple(board)
    out = _strength.get(key)
    if out is not None:
        return out
    rest = [c for c in DECK if c not in board]
    if len(board) == 4:
        runs = [[c] for c in rest]
    else:
        rng = np.random.default_rng(zlib.crc32("".join(key).encode()))
        runs = [list(rng.choice(rest, 2, replace=False)) for _ in range(40)]
    tot = np.zeros(len(HOLES))
    cnt = np.zeros(len(HOLES))
    for run in runs:
        full = list(board) + run
        q = percentile(full)
        live = ~dead_mask(full)
        tot[live] += q[live]
        cnt[live] += 1
    out = np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0)
    if len(_strength) > 20000:
        _strength.clear()
    _strength[key] = out
    return out


def prior(width: float, dead: np.ndarray) -> np.ndarray:
    k = max(10, min(len(ORDER), int(width * len(ORDER))))
    p = np.zeros(len(HOLES))
    p[ORDER[:k]] = 1.0
    p[dead] = 0
    if p.sum() == 0:
        p[~dead] = 1.0
    p /= p.sum()
    u = (~dead).astype(float)
    u /= u.sum()
    return (1 - FLOOR) * p + FLOOR * u


def sig(x):
    return 1.0 / (1.0 + np.exp(-x))


def match_threshold(b, q, k, rate) -> float:
    rate = min(max(rate, 1e-3), 1 - 1e-3)
    lo, hi = -2.0, 3.0
    for _ in range(40):
        t = (lo + hi) / 2
        if (b * sig(k * (q - t))).sum() > rate:
            lo = t
        else:
            hi = t
    return (lo + hi) / 2


def size_bucket(frac: float) -> int:
    return sum(frac >= e for e in SIZE_EDGES)


def p_continue(b, q, rate, k=K):
    return sig(k * (q - match_threshold(b, q, k, rate)))


def update_on_response(b, q, kind, cont_rate, raise_rate, k=K, eps=EPS):
    """Bayes update for a response ('f', 'c', 'r') to a bet."""
    pc = p_continue(b, q, cont_rate, k)
    pr = np.minimum(p_continue(b, q, raise_rate, k), pc) if raise_rate > 0.002 else np.zeros_like(b)
    lik = {"f": 1 - pc, "c": pc - pr, "r": pr}[kind]
    out = b * ((1 - eps) * lik + eps / 3)
    s = out.sum()
    return out / s if s > 0 else b
