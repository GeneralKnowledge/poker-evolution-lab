"""Parametrised opponent profiles for the E1-B attack test (experiments/e1b_attack_prereg.md).

Two knobs are separated on purpose: how often a player reaches showdown (set mainly by how readily
it calls bets, `cthr`) and how often its bets are bluffs (`bluff`, `barrel`, `bluff_raise`).
Every bet/raise is tagged with the player's intent (`last_bet_bluff`) so the analysis can tell
whether a fold was against a bluff. Agents never see these tags.

Strength = Monte Carlo equity against random hands for the live opponents (cheap, 60 samples).
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, Action
from ..strategy import bet_sizing as bs
from ..strategy.equity import equity, preflop_rank
from .base import Agent, check_or_fold, preflop_raised

PROFILES = {
    # showdown low, bluffs ~never: the read E1-B is meant to act on
    "value": dict(vpip=0.22, pfr=0.16, vthr=0.62, cthr=0.62, bluff=0.0, barrel=0.0, bluff_raise=0.0, size=0.75),
    # showdown low, bluffs a lot: bets when checked to, barrels, gives up/folds when resisted
    "bluffer": dict(vpip=0.22, pfr=0.16, vthr=0.62, cthr=0.52, bluff=0.60, barrel=0.70, bluff_raise=0.20, size=0.75),
    # medium showdown, bluffs a lot
    "aggbal": dict(vpip=0.28, pfr=0.20, vthr=0.58, cthr=0.42, bluff=0.40, barrel=0.50, bluff_raise=0.10, size=0.75),
    # high showdown, bluffs ~never
    "station": dict(vpip=0.55, pfr=0.06, vthr=0.80, cthr=0.15, bluff=0.0, barrel=0.0, bluff_raise=0.0, size=0.5),
    # E2-B open-set probe only (never in a classifier's training set): loose, sticky, medium bluffs
    "novel": dict(vpip=0.38, pfr=0.26, vthr=0.55, cthr=0.33, bluff=0.25, barrel=0.35, bluff_raise=0.05, size=1.0),
}


class ProfileAgent(Agent):
    name = "profile"

    def __init__(self, seed: int = 0, **p):
        super().__init__(seed)
        self.p = dict(p)
        self.last_bet_bluff = False
        self.bluffing = False  # current hand: started a bluff line
        self.counts = {"bets": 0, "bluff_bets": 0}

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.bluffing = False
        self.last_bet_bluff = False

    def _bet(self, obs, bluff: bool) -> Action:
        a = bs.bet(obs, self.p["size"])
        if a.kind == "r":
            self.last_bet_bluff = bluff
            self.counts["bets"] += 1
            self.counts["bluff_bets"] += int(bluff)
        return a

    def act(self, obs):
        p = self.p
        if obs.street == 0:
            r = preflop_rank(obs.hole)
            raises = preflop_raised(obs)
            if raises == 0:
                if r >= 1 - p["pfr"]:
                    return self._bet_pre(obs, bs.open_raise(obs, 2.5))
                if r >= 1 - p["vpip"]:
                    return Action(CALL)
                return check_or_fold(obs)
            if r >= 1 - p["pfr"] * 0.3 and raises < 3:
                return self._bet_pre(obs, bs.three_bet(obs))
            if r >= 1 - p["vpip"] * 0.6 or obs.to_call <= 0:
                return Action(CALL)
            return Action(FOLD)
        n_opp = max(1, sum(obs.active) - 1)
        eq = equity(obs.hole, obs.board, n_opp, 60, self.rng)
        if obs.to_call == 0:
            if eq >= p["vthr"]:
                return self._bet(obs, False)
            go = p["barrel"] if self.bluffing else p["bluff"]
            if self.rng.random() < go:
                self.bluffing = True
                return self._bet(obs, True)
            self.bluffing = False
            return Action(CALL)
        if eq >= max(p["vthr"] + 0.1, 0.75):
            return self._bet(obs, False)
        if not self.bluffing and self.rng.random() < p["bluff_raise"] and eq < p["cthr"]:
            self.bluffing = True
            return self._bet(obs, True)
        self.bluffing = False  # a bluff that met resistance is abandoned
        if eq >= p["cthr"]:
            return Action(CALL)
        return Action(FOLD)

    def _bet_pre(self, obs, a):
        self.last_bet_bluff = False
        return a


class SwitchProfile(Agent):
    """Adaptive opponent: plays `value` for `period` hands (earning a low-showdown, no-bluff read),
    then `bluffer` for `period` hands, repeating. Same showdown style in both phases."""
    name = "switcher"

    def __init__(self, seed: int = 0, period: int = 100):
        super().__init__(seed)
        self.a, self.b = ProfileAgent(seed, **PROFILES["value"]), ProfileAgent(seed, **PROFILES["bluffer"])
        self.period, self.hands = period, 0
        self.cur = self.a

    @property
    def last_bet_bluff(self):
        return self.cur.last_bet_bluff

    @property
    def counts(self):
        return {k: self.a.counts[k] + self.b.counts[k] for k in self.a.counts}

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.cur = self.a if (self.hands // self.period) % 2 == 0 else self.b
        self.hands += 1
        self.cur.rng = self.rng
        self.cur.new_hand(seat, n)

    def act(self, obs):
        return self.cur.act(obs)
