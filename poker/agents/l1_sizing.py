"""Balanced-sizing candidate (grand plan M1 probe P1 and M2 exploiter X1; stream C, user decision 21 Dec 19:27).

The Level 1 reference sizes its first post-flop bet by hand class: value bets are pot-sized (all-in below
SPR 1.2) and bluffs are half-pot, so the size tells an observer what it holds (probe P1: half-pot bets are 52%
weak hands against a 12% base rate; X1 size reader +96 to +99 bb/100 heads-up).

This candidate makes exactly one change: when the reference has decided to bet (value bet or bluff /
continuation bet, with no bet to call), the size no longer depends on which: all-in if SPR < 1.2, otherwise
`size` x pot for both. Whether to bet, and every other decision (pre-flop, calls, raises, folds), is the
reference's, and the random generator is drawn exactly as the reference draws it. Ranges and the over-fold
leak (probe P3) are a separate promotion gate and are not touched here.

    make("e1b_hu_bal", seed)           size 0.75 x pot
    make("e1b_hu_bal:0.5", seed)       size 0.5 x pot
"""
from __future__ import annotations

from ..environment.actions import RAISE
from ..strategy import bet_sizing as bs
from ..strategy.pot_odds import spr
from .e1b_hu import E1BHUAgent

BETS = ("value bet", "bluff / continuation bet")


class BalancedSizingAgent(E1BHUAgent):
    name = "e1b_hu_bal"

    def __init__(self, seed: int = 0, size: float = 0.75, **kw):
        super().__init__(seed, **kw)
        self.size = size

    def _postflop(self, obs):
        a = super()._postflop(obs)
        if obs.to_call == 0 and a.kind == RAISE and self.last.get("why") in BETS:
            eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
            a = bs.all_in(obs) if spr(min(obs.my_stack, eff), obs.pot) < 1.2 else bs.bet(obs, self.size)
            self.last["sizing"] = "balanced"
        return a
