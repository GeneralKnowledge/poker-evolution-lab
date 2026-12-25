"""W3 information oracle (weakness programme, diagnostic only; never a candidate, never fair play).

L1.1 (`e1b_hu_sc`) with its own decision rules unchanged, but at the chosen node its equity estimate is
replaced by its true pot share against the live opponents' ACTUAL hole cards (Monte Carlo over the remaining
board). This is a clairvoyant information oracle: it tells how much of the loss is wrong beliefs (L1.1's
estimated ranges) rather than the response rule (thresholds, sizing, margins). It is an upper bound on the
value of better inference, not an achievable agent.

The true cards are read from the hand being played (the `holes` local of poker.environment.game.play_hand, found
on the call stack), so the engine is unchanged. Nodes as in w3_swap: post_facing, post_free, post_all.

    make("w3info:post_facing", seed)
"""
from __future__ import annotations

import sys

from . import mathematical
from .l1_shovecall import ShoveCallAgent
from ..strategy.equity import showdown_equity

NODES = ("post_facing", "post_free", "post_all")


def _true_holes():
    f = sys._getframe(1)
    while f is not None:
        if f.f_code.co_name == "play_hand" and "holes" in f.f_locals:
            return f.f_locals["holes"]
        f = f.f_back
    raise RuntimeError("w3info: not called from play_hand")


class InfoOracleAgent(ShoveCallAgent):
    name = "w3info"

    def __init__(self, seed: int = 0, node: str = "post_facing", samples: int = 200):
        super().__init__(seed)
        assert node in NODES, node
        self.node, self.oracle_samples = node, samples
        self.used = 0

    def use_oracle(self, obs) -> bool:
        if obs.street == 0:
            return False
        if self.node == "post_all":
            return True
        return (obs.to_call > 0) == (self.node == "post_facing")

    def act(self, obs):
        if not self.use_oracle(obs):
            return super().act(obs)
        holes = _true_holes()
        live = [holes[s] if (s == obs.seat or obs.active[s]) else None for s in range(obs.n_players)]
        rng = self.rng

        def true_equity(hole, board, widths, samples, _rng, keeps=None):
            return showdown_equity(live, list(board), self.oracle_samples, rng)[obs.seat]

        orig = mathematical.equity_vs_ranges
        mathematical.equity_vs_ranges = true_equity
        try:
            self.used += 1
            return super().act(obs)
        finally:
            mathematical.equity_vs_ranges = orig
