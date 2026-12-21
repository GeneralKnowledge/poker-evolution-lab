"""Tabular CFR, CFR+ and external-sampling MCCFR for two-player zero-sum games in poker/cfr/games.py.

A policy is {infokey: {action: probability}}. Solvers keep cumulative regrets and a weighted strategy sum per
information set; `average_policy()` is what converges to equilibrium.
"""
from __future__ import annotations

import random
from collections import defaultdict

from .games import CHANCE, TERMINAL


class _Tables:
    def __init__(self, game):
        self.game = game
        self.regret = defaultdict(lambda: defaultdict(float))
        self.strat_sum = defaultdict(lambda: defaultdict(float))
        self.legal = {}

    def current(self, key, legal):
        r = self.regret[key]
        pos = {a: max(r[a], 0.0) for a in legal}
        z = sum(pos.values())
        return {a: pos[a] / z for a in legal} if z > 0 else {a: 1.0 / len(legal) for a in legal}

    def average_policy(self):
        """Average strategy for every information set of the game (uniform where never visited)."""
        from .exploit import uniform_policy
        if not hasattr(self, "_all"):
            self._all = uniform_policy(self.game)
        out = dict(self._all)
        for key, legal in self.legal.items():
            s = self.strat_sum[key]
            z = sum(s[a] for a in legal)
            out[key] = {a: s[a] / z for a in legal} if z > 0 else {a: 1.0 / len(legal) for a in legal}
        return out


class CFR(_Tables):
    """Vanilla CFR (Zinkevich et al. 2007) with alternating updates; plus=True gives CFR+ (Tammelin 2014):
    regrets floored at 0 after each update and the average weighted linearly by iteration."""

    def __init__(self, game, plus: bool = False):
        super().__init__(game)
        self.plus = plus
        self.t = 0

    def iterate(self):
        self.t += 1
        for i in (0, 1):  # alternating: player 1's pass sees player 0's updated regrets
            self._delta = defaultdict(lambda: defaultdict(float))
            self._walk(self.game.initial(), i, 1.0, 1.0)
            # the current strategy stays fixed during a pass; regrets change only after it
            for key, d in self._delta.items():
                r = self.regret[key]
                for a, x in d.items():
                    r[a] += x
                    if self.plus:
                        r[a] = max(r[a], 0.0)

    def _walk(self, h, i, pi_i, pi_o):
        g = self.game
        p = g.player(h)
        if p == TERMINAL:
            u = g.utility(h)
            return u if i == 0 else -u
        if p == CHANCE:
            return sum(prob * self._walk(h + (a,), i, pi_i, pi_o * prob) for a, prob in g.chance_outcomes(h))
        key, legal = g.infokey(h), g.legal(h)
        self.legal[key] = legal
        sigma = self.current(key, legal)
        if p != i:
            return sum(sigma[a] * self._walk(h + (a,), i, pi_i, pi_o * sigma[a]) for a in legal)
        vals = {a: self._walk(h + (a,), i, pi_i * sigma[a], pi_o) for a in legal}
        v = sum(sigma[a] * vals[a] for a in legal)
        d = self._delta[key]
        w = self.t if self.plus else 1.0
        for a in legal:
            d[a] += pi_o * (vals[a] - v)
            self.strat_sum[key][a] += w * pi_i * sigma[a]
        return v


class ExternalSamplingMCCFR(_Tables):
    """External-sampling MCCFR (Lanctot et al. 2009): chance and the opponent are sampled, the traverser's actions
    are all explored. Average strategy updated at the opponent's nodes (stochastically weighted)."""

    def __init__(self, game, seed: int = 0):
        super().__init__(game)
        self.rng = random.Random(seed)

    def iterate(self):
        for i in (0, 1):
            self._walk(self.game.initial(), i)

    def _walk(self, h, i):
        g = self.game
        p = g.player(h)
        if p == TERMINAL:
            u = g.utility(h)
            return u if i == 0 else -u
        if p == CHANCE:
            outs = g.chance_outcomes(h)
            a = self.rng.choices([o[0] for o in outs], weights=[o[1] for o in outs])[0]
            return self._walk(h + (a,), i)
        key, legal = g.infokey(h), g.legal(h)
        self.legal[key] = legal
        sigma = self.current(key, legal)
        if p != i:
            for a in legal:
                self.strat_sum[key][a] += sigma[a]
            a = self.rng.choices(legal, weights=[sigma[x] for x in legal])[0]
            return self._walk(h + (a,), i)
        vals = {a: self._walk(h + (a,), i) for a in legal}
        v = sum(sigma[a] * vals[a] for a in legal)
        for a in legal:
            self.regret[key][a] += vals[a] - v
        return v
