"""Known-parameter opponents for the Opponent Intelligence Lab (P2.0)."""
from __future__ import annotations

import random

from ..agents.base import Agent
from ..agents.genome import BOUNDS, GenomeAgent


def random_genome(rng: random.Random) -> dict:
    return {g: round(rng.uniform(lo, hi), 4) for g, (lo, hi) in BOUNDS.items()}


class Switcher(Agent):
    """Plays genome A until hand `switch_at`, then genome B (both are full GenomeAgents seeing every result)."""

    name = "switcher"

    def __init__(self, seed: int, genome_a: dict, genome_b: dict, switch_at: int, samples: int = 150):
        super().__init__(seed)
        self.a = GenomeAgent(seed, genome_a, samples=samples)
        self.b = GenomeAgent(seed + 7, genome_b, samples=samples)
        self.switch_at, self.hands = switch_at, 0

    @property
    def active(self):
        return self.a if self.hands < self.switch_at else self.b

    def new_hand(self, seat, n):
        self.hands += 1
        self.a.new_hand(seat, n)
        self.b.new_hand(seat, n)

    def act(self, obs):
        return self.active.act(obs)

    def end_hand(self, result):
        self.a.end_hand(result)
        self.b.end_hand(result)


class PatternSwitcher(Agent):
    """One GenomeAgent whose genome changes over the session by a schedule (evaluation ground truth only).

    pattern  abrupt    genome A until `at`, then B
             gradual   linear blend A -> B from `at` over `ramp` hands
             repeated  A and B alternate every `period` hands, first change at `period`
    `changes()` lists the hands at which the behaviour starts to change.
    """

    name = "pattern_switcher"

    def __init__(self, seed, genome_a, genome_b, pattern, at=0, ramp=0, period=0, samples=150):
        from ..agents.genome import clamp, to_params
        super().__init__(seed)
        self._to_params, self._clamp = to_params, clamp
        self.inner = GenomeAgent(seed, genome_a, samples=samples)
        self.ga, self.gb = clamp(genome_a), clamp(genome_b)
        self.pattern, self.at, self.ramp, self.period = pattern, at, ramp, period
        self.hands = 0

    def changes(self, horizon):
        if self.pattern == "repeated":
            return list(range(self.period, horizon, self.period))
        return [self.at]

    def _genome(self, h):
        if self.pattern == "abrupt":
            return self.ga if h < self.at else self.gb
        if self.pattern == "gradual":
            w = min(1.0, max(0.0, (h - self.at) / max(1, self.ramp)))
            return {k: (1 - w) * self.ga[k] + w * self.gb[k] for k in self.ga}
        return self.ga if (h // self.period) % 2 == 0 else self.gb

    def new_hand(self, seat, n):
        self.inner.p = {**self.inner.DEFAULTS, **self._to_params(self._genome(self.hands))}
        self.hands += 1
        self.inner.new_hand(seat, n)

    def act(self, obs):
        return self.inner.act(obs)

    def end_hand(self, result):
        self.inner.end_hand(result)

    @property
    def rng(self):
        return self.inner.rng

    @rng.setter
    def rng(self, value):
        if "inner" in self.__dict__:
            self.inner.rng = value
