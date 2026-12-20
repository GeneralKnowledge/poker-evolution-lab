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
