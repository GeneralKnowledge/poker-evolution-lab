"""Heads-up push/fold No-Limit Hold'em, solved with CFR+ (first heads-up short-stack CFR experiment).

Game: both players have S big blinds (effective). The button posts the small blind (0.5) and either folds or
moves all-in; facing the all-in the big blind folds or calls. Chips only (no ICM). Antes optional.

Hands are grouped into the 169 strategic classes (pairs, suited, offsuit); a class's 4/6/12 combos play the
same strategy. Card removal is kept exactly in the weights: w[i, j] = number of compatible (combo of i, combo
of j) pairs. Showdown equity of class i against class j is estimated by Monte Carlo over compatible combo
pairs and full boards (phevaluator), cached on disk with its sample count and seed.

The solver is vectorised CFR+ (regret floor at 0, linear averaging) on the two 169-entry strategies; exact
best responses give the exploitability (in big blinds per hand, average of the two seats' gains).
"""
from __future__ import annotations

import itertools
import json
import os
import random

import numpy as np

RANKS = "23456789TJQKA"
SUITS = "cdhs"
DECK = [r + s for r in RANKS for s in SUITS]


def classes() -> list[str]:
    out = []
    for i in range(12, -1, -1):
        for j in range(12, -1, -1):
            a, b = RANKS[i], RANKS[j]
            if i == j:
                out.append(a + b)
            elif i > j:
                out.append(a + b + "s")
            else:
                out.append(b + a + "o")
    return out


CLASSES = classes()
INDEX = {c: k for k, c in enumerate(CLASSES)}


def class_of(c1: str, c2: str) -> str:
    r1, r2 = RANKS.index(c1[0]), RANKS.index(c2[0])
    if r1 < r2:
        c1, c2, r1, r2 = c2, c1, r2, r1
    if r1 == r2:
        return c1[0] + c2[0]
    return c1[0] + c2[0] + ("s" if c1[1] == c2[1] else "o")


def combos(cls: str) -> list[tuple[str, str]]:
    return [(a, b) for a, b in itertools.combinations(DECK, 2) if class_of(a, b) == cls]


COMBOS = [combos(c) for c in CLASSES]


def weights() -> np.ndarray:
    w = np.zeros((169, 169))
    for i, ci in enumerate(COMBOS):
        for j, cj in enumerate(COMBOS):
            w[i, j] = sum(1 for a in ci for b in cj if not set(a) & set(b))
    return w


def equity_matrix(samples: int = 2000, seed: int = 20261221, cache: str | None = None) -> np.ndarray:
    """E[i, j] = showdown equity (win + tie/2) of class i against class j, card removal respected."""
    if cache and os.path.exists(cache):
        d = json.load(open(cache))
        if d["samples"] == samples and d["seed"] == seed:
            return np.array(d["E"])
    from phevaluator import evaluate_cards
    rng = random.Random(seed)
    E = np.full((169, 169), 0.5)
    for i in range(169):
        for j in range(i, 169):
            pairs = [(a, b) for a in COMBOS[i] for b in COMBOS[j] if not set(a) & set(b)]
            if not pairs:
                continue
            tot = 0.0
            for _ in range(samples):
                a, b = pairs[rng.randrange(len(pairs))]
                rest = [c for c in DECK if c not in a and c not in b]
                board = rng.sample(rest, 5)
                x, y = evaluate_cards(*a, *board), evaluate_cards(*b, *board)
                tot += 1.0 if x < y else 0.5 if x == y else 0.0
            E[i, j] = tot / samples
            E[j, i] = 1.0 - E[i, j]
    if cache:
        json.dump({"samples": samples, "seed": seed, "E": E.tolist()}, open(cache, "w"))
    return E


class PushFold:
    """Chip-EV push/fold game at effective stack S big blinds (button = small blind)."""

    def __init__(self, S: float, E: np.ndarray, W: np.ndarray, ante: float = 0.0):
        self.S, self.E, self.W = S, E, W
        self.p_i = W.sum(1) / W.sum()  # probability of holding class i
        self.ante = ante
        # payoffs to the button, per class pair, in big blinds
        self.fold = -(0.5 + ante)
        self.steal = 1.0 + ante
        self.showdown = (S + ante) * (2 * E - 1)

    def button_values(self, q):
        """Value to the button of pushing with each class, given the big blind's call probabilities q[j]."""
        pay = (1 - q)[None, :] * self.steal + q[None, :] * self.showdown
        return (self.W * pay).sum(1) / self.W.sum(1)

    def bb_values(self, p):
        """Value to the big blind of calling vs folding, per class j, given the button's push probabilities p[i]."""
        # BB call payoff = -showdown (zero-sum), fold payoff = -steal; conditional on facing a push.
        wp = self.W * p[:, None]
        z = wp.sum(0)
        call = (wp * -self.showdown).sum(0) / np.maximum(z, 1e-12)
        return call, np.full(169, -self.steal), z

    def value(self, p, q):
        """Expected value to the button (big blinds per hand)."""
        push = self.button_values(q)
        return float((self.W.sum(1) * (p * push + (1 - p) * self.fold)).sum() / self.W.sum())

    def exploitability(self, p, q) -> float:
        """Mean gain of the two best responses over the current pair (0 at equilibrium)."""
        v = self.value(p, q)
        br_btn = float((self.W.sum(1) * np.maximum(self.button_values(q), self.fold)).sum() / self.W.sum())
        call, fold, z = self.bb_values(p)
        # value to BB of best response, over all deals: pushes -> max(call, fold); non-pushes -> +fold of button
        tot = self.W.sum()
        nonpush = float((self.W.sum(1) * (1 - p)).sum() / tot) * -self.fold
        br_bb = nonpush + float((z * np.maximum(call, fold)).sum() / tot)
        return 0.5 * ((br_btn - v) + (br_bb + v))

    def solve(self, iters: int = 2000):
        """CFR+ with linear averaging. Returns average (p, q) and the exploitability curve."""
        rp, rq = np.zeros((169, 2)), np.zeros((169, 2))
        sp, sq = np.zeros(169), np.zeros(169)
        curve = []
        for t in range(1, iters + 1):
            p = _rm(rp)
            q = _rm(rq)
            # button
            u_push = self.button_values(q)
            u = p * u_push + (1 - p) * self.fold
            rp[:, 0] = np.maximum(rp[:, 0] + (u_push - u), 0)
            rp[:, 1] = np.maximum(rp[:, 1] + (self.fold - u), 0)
            sp += t * p
            # big blind (alternating update: uses the new button strategy)
            p2 = _rm(rp)
            call, fold, _z = self.bb_values(p2)
            uq = q * call + (1 - q) * fold
            rq[:, 0] = np.maximum(rq[:, 0] + (call - uq), 0)
            rq[:, 1] = np.maximum(rq[:, 1] + (fold - uq), 0)
            sq += t * q
            if t in (10, 100, 1000) or t == iters:
                norm = t * (t + 1) / 2
                curve.append((t, self.exploitability(sp / norm, sq / norm)))
        norm = iters * (iters + 1) / 2
        return sp / norm, sq / norm, curve


def _rm(r):
    pos = np.maximum(r, 0)
    z = pos.sum(1)
    out = np.where(z > 0, pos[:, 0] / np.where(z > 0, z, 1), 0.5)
    return out


def range_share(prob, W) -> float:
    """Share of all 1,326 combos played with the given per-class probabilities."""
    n = np.array([len(c) for c in COMBOS])
    return float((n * prob).sum() / 1326)
