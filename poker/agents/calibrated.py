"""E1-A with a calibration layer on its post-flop equity belief (EXPERIMENTAL; E1-A itself stays frozen).

The layer is a table: believed-equity decile -> additive shift, fitted on dev seed 437 (research/e1a_narrowing.py,
results/e1a_calibration.json) from E1-A's own beliefs vs its equity against the hands opponents actually held.
It is applied only where it was fitted: post-flop decisions facing a bet. Everything else is E1-A unchanged.
"""
from __future__ import annotations

import json

from . import mathematical as _m
from .mathematical import MathematicalAgent


class CalibratedMathematicalAgent(MathematicalAgent):
    name = "mathematical_cal"

    def __init__(self, seed: int = 0, table: str = "results/e1a_calibration.json", **kw):
        super().__init__(seed, **kw)
        t = json.load(open(table))
        self.shift = {int(k): v for k, v in t["shift_by_decile"].items()}

    def calibrate(self, e: float) -> float:
        return min(1.0, max(0.0, e + self.shift.get(min(9, int(e * 10)), 0.0)))

    def _postflop(self, obs):
        if obs.to_call <= 0:
            return super()._postflop(obs)
        orig = _m.equity_vs_ranges

        def calibrated(*a, **k):
            raw = orig(*a, **k)
            self._raw_eq = raw
            return self.calibrate(raw)
        _m.equity_vs_ranges = calibrated
        try:
            act = super()._postflop(obs)
        finally:
            _m.equity_vs_ranges = orig
        self.last["eq_raw"] = round(self._raw_eq, 3)
        return act


class OpponentReader:
    """Public-action opponent beliefs for the range specialist (experiment B1). Uses only finished hands' public
    results (no hidden cards): the P2 per-opponent model (k = 5, shrunk to the population)."""

    def __init__(self, k: float = 5.0):
        from poker.intel.reader import IndividualModel, PopulationModel
        self.pop = PopulationModel()
        self.ind = IndividualModel(self.pop, k)

    def update(self, result) -> None:
        from poker.intel.reader import decisions
        for player, ctx, a in decisions(result):
            self.ind.observe(player, ctx, a)
            self.pop.observe(player, ctx, a)

    def bettor_belief(self, obs):
        """(q, n): probability that the last bettor on this street bets/raises in that spot, and how many of that
        player's actions the reader has seen. (0.5, 0) when nobody else bet this street."""
        from poker.intel.reader import context
        ev = next((e for e in reversed(obs.history) if e.street == obs.street and e.kind == "r"
                   and e.seat != obs.seat), None)
        if ev is None:
            return 0.5, 0
        player = obs.players[ev.seat]
        p = self.ind.predict(player, context(ev, obs.n_players, obs.bb))
        return p.get("r", 0.0), self.ind.n_obs[player]


class CalibratedOpponentAgent(CalibratedMathematicalAgent):
    """B1: the calibration shift depends on believed-equity decile AND the reader's belief about the bettor
    (q band), falling back to the decile-only shift where the fit had no data. Fitted on dev seed 444."""
    name = "mathematical_cal_opp"

    def __init__(self, seed: int = 0, table: str = "results/b1_calibration_table.json", **kw):
        super().__init__(seed, table=table, **kw)
        t = json.load(open(table))
        self.q_bands = tuple(t["q_bands"])
        self.shift_q = {tuple(int(x) for x in k.split(",")): v for k, v in t["shift_by_decile_qband"].items()}
        self.reader = OpponentReader()
        self._q = 0.5

    def qband(self, q: float) -> int:
        return 0 if q < self.q_bands[0] else 1 if q < self.q_bands[1] else 2

    def calibrate(self, e: float) -> float:
        d = min(9, int(e * 10))
        s = self.shift_q.get((d, self.qband(self._q)), self.shift.get(d, 0.0))
        return min(1.0, max(0.0, e + s))

    def _postflop(self, obs):
        if obs.to_call > 0:
            self._q, n = self.reader.bettor_belief(obs)
        act = super()._postflop(obs)
        if obs.to_call > 0:
            self.last["opp_q"] = round(self._q, 3)
        return act

    def end_hand(self, result):
        self.reader.update(result)
        super().end_hand(result)
