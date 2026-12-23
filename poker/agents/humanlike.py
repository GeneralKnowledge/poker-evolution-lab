"""Human-like opponent for M7 "Holds up outside our own bots", basic version.

Plays from a table fitted on real human hands (research/fit_humanlike.py; default: the professional players
of the PHH Pluribus hands): for (street, facing a bet or not, hand-strength quintile) it samples fold /
call-or-check / raise-or-bet from the humans' counted frequencies, and a raise size from their size
distribution in that spot. Held out of every training and tuning set; evaluation opponent only.
Provenance: historical cash-game play at 100 bb, not SNG play.
"""
from __future__ import annotations

import functools
import json

from ..environment.actions import CALL, FOLD, Action
from ..strategy import bet_sizing as bs
from .base import Agent


@functools.lru_cache(maxsize=4)
def load(path: str) -> dict:
    return json.load(open(path))


class HumanLikeAgent(Agent):
    name = "humanlike"

    def __init__(self, seed: int = 0, model: str = "results/humanlike_pluribus_pros.json"):
        super().__init__(seed)
        self.m = load(model)
        self.last: dict = {}

    def explain(self) -> dict:
        return dict(self.last)

    def act(self, obs) -> Action:
        from research.fit_humanlike import key, strength  # same features as the fit
        s = strength(list(obs.hole), list(obs.board))
        k = key(obs.street, obs.to_call > 0, s)
        cell = self.m["table"].get(k, {"acts": {"f": 1, "c": 1, "r": 1}, "sizes": {"0.75": 1}})
        legal = ["c"] + (["f"] if obs.to_call > 0 and obs.can_fold else []) + (["r"] if obs.can_raise else [])
        w = [cell["acts"].get(a, 1) for a in legal]
        a = self.rng.choices(legal, weights=w)[0]
        self.last = {"why": f"human table {k}", "act": a}
        if a == "f":
            return Action(FOLD)
        if a == "c":
            return Action(CALL)
        sizes = list(cell["sizes"])
        frac = float(self.rng.choices(sizes, weights=[cell["sizes"][x] for x in sizes])[0])
        return bs.bet(obs, frac)
